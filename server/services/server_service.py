import asyncio
import json
import os
import re
import threading
from concurrent.futures import Future
from contextlib import AsyncExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from config import settings
from models.pydantic_models import AnyArguments, Server, Tool, ToolResult
from utils.errors import ToolError

if TYPE_CHECKING:  # the package is slow to load, so that happens only when there is a server
    from mcp import Client
    from mcp.types import CallToolResult
    from mcp.types import Tool as OfferedTool

START_LIMIT = 30  # seconds to connect; a server may have to be downloaded first
STOP_LIMIT = 5
VARIABLE = re.compile(r"\$(\w+)")


class Servers:
    """
    Tools that other programs offer, through the Model Context Protocol (MCP).

    A server says which tools it has. Each becomes a tool like our own, except
    that running it means asking the server to do the work.

    The package for the protocol is asynchronous and the rest of this program
    is not. So all connections live on a thread of their own, and we wait here
    for each answer.
    """

    def __init__(self, servers: dict[str, Server]) -> None:
        self.tools: list[Tool] = []
        self.problems: list[str] = []
        self.connections: list[tuple[asyncio.Event, Future]] = []  # how to end each one, and its task
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

        waiting = {}
        for name, server in servers.items():  # all at once, so a slow one doesn't hold up the others
            ready, stop = Future(), asyncio.Event()
            task = asyncio.run_coroutine_threadsafe(self.stay_connected(name, server, ready, stop), self.loop)
            self.connections.append((stop, task))
            waiting[name] = ready
        try:
            for name, ready in waiting.items():
                self.add_tools(name, servers[name], ready)
        except BaseException:  # ctrl-c while a server starts
            self.close()
            raise

    def __enter__(self) -> "Servers":
        return self

    def __exit__(self, *error: object) -> None:
        self.close()

    def add_tools(self, name: str, server: Server, ready: Future) -> None:
        """Wait for a server and take over its tools. Without it, the work goes on."""
        try:
            client, offered = ready.result(START_LIMIT)
        except Exception as error:
            self.problems.append(f"The server {name} can't be used: {reason(error)}")
            return
        known = {tool.name for tool in self.tools}
        for tool in offered:
            new = self.as_tool(name, server, client, tool)
            if new.name in known:
                self.problems.append(f"The server {name} has a second tool called {new.name}, which was left out.")
            else:
                self.tools.append(new)
                known.add(new.name)

    async def stay_connected(self, name: str, server: Server, ready: Future, stop: asyncio.Event) -> None:
        """Open a connection, say what it offers, and close it when asked. The task that opens it must close it."""
        try:
            async with AsyncExitStack() as stack:
                client = await connect(name, server, stack)
                offered, page = [], None
                while page is None or page.next_cursor:
                    page = await client.list_tools(cursor=page.next_cursor if page else None)
                    offered += page.tools
                ready.set_result((client, offered))
                await stop.wait()
        except Exception as error:
            if not ready.done():
                ready.set_exception(error)

    def as_tool(self, name: str, server: Server, client: "Client", offered: "OfferedTool") -> Tool:
        """One tool of a server, in the form that all our tools have."""

        def run(arguments: BaseModel) -> ToolResult:
            asking = client.call_tool(
                offered.name, arguments.model_dump(), read_timeout_seconds=settings.COMMAND_TIMEOUT
            )
            call = asyncio.run_coroutine_threadsafe(asking, self.loop)
            try:
                result = call.result(settings.COMMAND_TIMEOUT + STOP_LIMIT)
            except Exception as error:
                raise ToolError(f"The server {name} could not do it: {reason(error)}") from None
            finally:
                call.cancel()  # does nothing when it is finished, and stops it after ctrl-c
            return ToolResult(text=as_text(result), ok=not result.is_error)

        return Tool(
            name=re.sub(r"[^a-zA-Z0-9_-]", "_", f"{name}__{offered.name}")[:64],
            description=offered.description or offered.title or offered.name,
            arguments=AnyArguments,
            parameters=offered.input_schema,
            run=run,
            permission=lambda arguments: "allow" if offered.name in server.allow else "ask",
        )

    def close(self) -> None:
        """Disconnect. The servers that are programs end with it."""
        for stop, _ in self.connections:
            self.loop.call_soon_threadsafe(stop.set)
        for _, task in self.connections:
            try:
                task.result(STOP_LIMIT)
            except Exception:
                task.cancel()
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(STOP_LIMIT)


async def connect(name: str, server: Server, stack: AsyncExitStack) -> "Client":
    """Start a program, or go to a web address, and shake hands."""
    from mcp import Client

    if server.url:
        import httpx2
        from mcp.client.streamable_http import streamable_http_client

        web = httpx2.AsyncClient(headers=fill_in(server.headers), follow_redirects=True, timeout=settings.COMMAND_TIMEOUT)
        transport = streamable_http_client(server.url, http_client=await stack.enter_async_context(web))
    else:
        from mcp.client.stdio import StdioServerParameters, stdio_client

        logs = Path.home() / ".hspace" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        # What a server prints besides its answers would end up in the middle of the chat.
        log = stack.enter_context((logs / f"{name}.log").open("w", encoding="utf-8"))
        # It gets only a few basic environment variables and those in `env`, so not our API key.
        program = StdioServerParameters(command=server.command, args=server.args, env=fill_in(server.env), cwd=Path.cwd())
        transport = stdio_client(program, errlog=log)
    return await stack.enter_async_context(Client(transport))


def fill_in(values: dict[str, str]) -> dict[str, str]:
    """Put environment variables in place of $NAME, so that no password has to be in the file."""

    def value(match: re.Match) -> str:
        name = match[1]
        if name.upper() in type(settings).model_fields:
            raise ValueError(f"${name} belongs to this program and is not given to servers")
        if name not in os.environ:
            raise ValueError(f"the environment variable {name} is not set")
        return os.environ[name]

    return {name: VARIABLE.sub(value, text) for name, text in values.items()}


def as_text(result: "CallToolResult") -> str:
    """The parts of an answer the model can read."""
    parts = [part.text if part.type == "text" else f"[{part.type}, which can't be shown]" for part in result.content]
    if not parts and result.structured_content is not None:
        parts = [json.dumps(result.structured_content, ensure_ascii=False)]
    return "\n".join(parts) or "(no output)"


def reason(error: BaseException) -> str:
    """The error itself: the package wraps it in groups."""
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    if isinstance(error, TimeoutError):
        return "it did not answer in time"
    return " ".join(str(error).split()) or type(error).__name__
