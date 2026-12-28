from pathlib import Path

from config import settings
from models.pydantic_models import ExploreArguments, Message, Tool, ToolResult
from services.agent_service import run_agent
from services.file_service import read_file_tool
from services.history_service import History
from services.model_service import ask_model
from services.search_service import find_files_tool, search_tool
from services.seen_service import seen_files
from services.toolbox import Toolbox
from utils.screen import Screen

TIME_IS_UP = "Stop looking now. Report what you have found so far, and what is still open."


def explore_tool(screen: Screen) -> Tool:
    """
    The explorer: a second agent that looks something up and reports back.

    Finding out how something works takes many searches and files, and all of
    that would stay in the conversation and be paid for with every request. The
    explorer has a conversation of its own, which is thrown away afterwards.

    It is the same agent with fewer tools: it can only look. It has no
    explorer either, so it can't start more of itself.
    """

    def explore(arguments: ExploreArguments) -> ToolResult:
        instructions = settings.EXPLORE_PROMPT_PATH.read_text(encoding="utf-8").format(folder=Path.cwd())
        history = History([
            Message(role="system", content=instructions),
            Message(role="user", content=arguments.question),
        ])  # fmt: skip
        screen.note(f"\nexploring: {arguments.question}")
        toolbox = Toolbox([find_files_tool, search_tool, read_file_tool])
        with seen_files.apart():  # what the explorer reads, the main agent has not read
            spent = run_agent(history, toolbox, screen.beside(), rounds=settings.EXPLORE_ROUNDS)
        if history.messages[-1].role == "tool":  # it was still looking when its rounds were over
            history.add(Message(role="user", content=TIME_IS_UP))
            reply = ask_model(history.messages, tools=[])
            spent += reply.usage
            history.add(Message(role="assistant", content=reply.text))
        report = history.messages[-1].content.strip()
        return ToolResult(text=report or "The explorer came back without a report.", ok=bool(report), usage=spent)

    return Tool(
        name="explore",
        description=(
            "Send a question about the project to a second agent that reads and searches, and get its report. "
            "Good for finding out how something works across many files. It can't see this conversation."
        ),
        arguments=ExploreArguments,
        run=explore,
        permission=lambda arguments: "allow",
    )
