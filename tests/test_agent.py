from pydantic import BaseModel

from config import settings
from models.pydantic_models import Message, Tool, ToolCall, ToolResult
from services.agent_service import run_agent
from services.toolbox import Toolbox
from utils.text_utils import first_lines, shorten_middle


class SayArguments(BaseModel):
    text: str


say = Tool(
    name="say",
    description="Repeat a text",
    arguments=SayArguments,
    run=lambda arguments: ToolResult(text=arguments.text),
)


def call(text: str, number: int = 1, **more: object) -> ToolCall:
    arguments = SayArguments(text=text).model_dump_json()
    return ToolCall(id=f"call-{number}", name="say", arguments=arguments, **more)


def start(messages: list[Message], shown: list[str] | None = None):
    show = (shown if shown is not None else []).append
    return run_agent(messages, Toolbox([say]), lambda tool, arguments: True, show)


def test_results_go_back_until_the_model_is_done(provider):
    fake = provider([[call("one", 1), call("two", 2)], call("three", 3), "all done"])
    messages, shown = [Message(role="user", content="go")], []
    spent = start(messages, shown)

    assert shown == ["one", "two", "three", "all done"]
    assert (spent.prompt_tokens, spent.completion_tokens) == (300, 30)
    roles = [message["role"] for message in fake.requests[2]["messages"]]
    assert roles == ["user", "assistant", "tool", "tool", "assistant", "tool"]
    assert fake.requests[1]["messages"][2] == {"role": "tool", "content": "one", "tool_call_id": "call-1"}
    assert messages[-1] == Message(role="assistant", content="all done")


def test_the_model_reads_its_own_mistake(provider):
    fake = provider([ToolCall(id="1", name="fly", arguments="{}"), "sorry"])
    start([Message(role="user", content="go")])
    assert "no tool called fly" in fake.requests[1]["messages"][-1]["content"]


def test_gemini_gets_its_notes_back(provider):
    notes = {"google": {"thought_signature": "abc"}}
    fake = provider([call("hi", extra_content=notes), "ok"])
    start([Message(role="user", content="go")])
    assert fake.requests[1]["messages"][1]["tool_calls"][0]["extra_content"] == notes


def test_it_stops_when_the_rounds_run_out(provider, monkeypatch):
    monkeypatch.setattr(settings, "MAX_ROUNDS", 2)
    fake, shown = provider([call("again")] * 5), []
    start([Message(role="user", content="go")], shown)
    assert len(fake.requests) == 2 and "stopped after 2 rounds" in shown[-1]


def test_the_key_and_the_middle_of_long_results_stay_here(provider):
    fake = provider([call("the key is test-key"), call("a" * 50_000 + "end"), "ok"])
    start([Message(role="user", content="go")])
    assert fake.requests[1]["messages"][-1]["content"] == "the key is [hidden]"
    long = fake.requests[2]["messages"][-1]["content"]
    assert len(long) < 21_000 and "characters left out" in long and long.endswith("end")


def test_shortening():
    assert shorten_middle("short", 100) == first_lines("short", 3) == "short"
    assert first_lines("1\n2\n3\n4", 2) == "1\n2\n... 2 more lines"
