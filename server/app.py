import argparse
import sys

from config import settings
from services.chat_service import Chat
from services.explore_service import explore_tool
from services.file_service import read_file_tool
from services.model_service import ModelError
from services.plan_service import update_plan_tool
from services.search_service import find_files_tool, search_tool
from services.shell_service import shell_tool
from services.skill_service import find_skills, open_skill_tool
from services.toolbox import Toolbox
from services.write_service import edit_file_tool, write_file_tool
from utils.screen import Screen


def main(arguments: list[str] | None = None) -> None:
    """Open a chat, or do one task if there is a prompt on the command line."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="*", help="one task; leave it out to open a chat")
    parser.add_argument("--resume", action="store_true", help="go on with the last chat in this folder")
    parser.add_argument("--model", metavar="NAME", help="use another model than MODEL_NAME this time")
    options = parser.parse_args(arguments)
    if options.model:
        settings.MODEL_NAME = options.model

    screen = Screen()
    search = find_skills()
    for problem in search.problems:
        screen.note(problem)
    tools = [
        shell_tool, read_file_tool, find_files_tool, search_tool, explore_tool(screen),
        write_file_tool, edit_file_tool, update_plan_tool,
    ]  # fmt: skip
    if search.skills:
        tools.append(open_skill_tool)

    chat = Chat(Toolbox(tools), screen)
    if options.resume:
        chat.open_last()
    if not options.prompt:
        chat.run()
        return
    try:
        chat.send(" ".join(options.prompt))
    except ModelError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.") from None


# main entry point
if __name__ == "__main__":
    # Windows can't show every character unless it is told to use UTF-8.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
