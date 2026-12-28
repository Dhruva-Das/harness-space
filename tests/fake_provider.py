"""A stand-in for the model provider: a small web server on this PC with prepared answers.

The tests use the real client against it, with no key, no internet and no cost.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from models.pydantic_models import ToolCall


def as_message(answer: str | ToolCall | list[ToolCall]) -> dict:
    """An answer the way the provider writes it."""
    if isinstance(answer, str):
        return {"role": "assistant", "content": answer}
    calls = answer if isinstance(answer, list) else [answer]
    tool_calls = [call.for_provider() for call in calls]
    return {"role": "assistant", "content": None, "tool_calls": tool_calls}


class FakeProvider:
    def __init__(self, answers: list[str | int | ToolCall | list[ToolCall]]) -> None:
        """An answer is a text, one or more tool calls, or a number to fail with that HTTP status."""
        self.answers = list(answers)
        self.requests: list[dict] = []  # everything that was sent, for tests to look at
        self.sizes: list[int] = []  # prompt tokens to report for each request; 100 when empty
        self.live: list[str] = []  # the <live> block of each request, kept apart
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                size = fake.sizes.pop(0) if fake.sizes else 100
                if request["messages"][-1]["content"].startswith("<live>"):
                    fake.live.append(request["messages"].pop()["content"])
                fake.requests.append(request)
                answer = fake.answers.pop(0)
                if isinstance(answer, int):
                    self.send(answer, [{"error": {"code": answer, "message": "no such model"}}])
                    return
                self.send(
                    200,
                    {
                        "id": "fake",
                        "object": "chat.completion",
                        "created": 0,
                        "model": "test-model",
                        "choices": [
                            {
                                "index": 0,
                                "finish_reason": "stop",
                                "message": as_message(answer),
                            }
                        ],
                        "usage": {"prompt_tokens": size, "completion_tokens": 10, "total_tokens": size + 10},
                    },
                )

            def send(self, status: int, content: dict | list) -> None:
                body = json.dumps(content).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
