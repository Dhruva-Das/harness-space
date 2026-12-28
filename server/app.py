import argparse
import sys
from contextlib import nullcontext

from config import settings
from services.chat_service import Chat
from services.custom_service import check_names, custom_tool, load_custom_settings
from services.explore_service import explore_tool
from services.file_service import read_file_tool
from services.model_service import ModelError
from services.plan_service import update_plan_tool
from services.report_service import run_for_program
from services.search_service import find_files_tool, search_tool
from services.server_service import Servers
from services.shell_service import shell_tool_with
from services.skill_service import find_skills, open_skill_tool
from services.toolbox import Toolbox
from services.write_service import edit_file_tool, write_file_tool
from utils.record_screen import RecordScreen
from utils.screen import Screen


def main(arguments: list[str] | None = None) -> None:
    """Open a chat, or do one task if there is a prompt on the command line."""
    parser = argparse.ArgumentParser(description="A coding agent harness")
    parser.add_argument("prompt", nargs="*", help="one task, or - for text that is piped in; leave it out to open a chat")
    parser.add_argument("--resume", action="store_true", help="go on with the last chat in this folder")
    parser.add_argument("--model", metavar="NAME", help="use another model than MODEL_NAME this time")
    parser.add_argument("--json", action="store_true", help="print a report for a program to read")
    parser.add_argument("--yes", action="store_true", help="allow everything that is not blocked, without asking")
    parser.add_argument("--trust", action="store_true", help="use the project's own .hspace/settings.json")
    options = parser.parse_args(arguments)
    if options.json and not options.prompt:
        parser.error("--json needs a prompt")
    if options.model:
        settings.MODEL_NAME = options.model

    screen = RecordScreen(approve=options.yes) if options.json else Screen(approve=options.yes)
    custom, ignored = load_custom_settings(trust=options.trust)
    if ignored:
        screen.note(ignored)
    search = find_skills()
    for problem in search.problems:
        screen.note(problem)
    tools = [
        shell_tool_with(custom.commands), read_file_tool, find_files_tool, search_tool, explore_tool(screen),
        write_file_tool, edit_file_tool, update_plan_tool, *map(custom_tool, custom.tools),
    ]  # fmt: skip
    if search.skills:
        tools.append(open_skill_tool)

    with screen.thinking("connecting") if custom.servers else nullcontext():
        servers = Servers(custom.servers)
    with servers:
        for problem in servers.problems:
            screen.note(problem)
        tools += servers.tools
        check_names(tools)
        start(Chat(Toolbox(tools), screen, custom.instructions), screen, options)


def start(chat: Chat, screen: Screen, options: argparse.Namespace) -> None:
    """Open the chat, do one task, or do one task and print a report."""
    if options.resume:
        chat.open_last()
    if not options.prompt:
        chat.run()
        return
    prompt = " ".join(sys.stdin.read() if word == "-" else word for word in options.prompt)
    try:
        if options.json:
            report = run_for_program(chat, screen, prompt)
            print(report.model_dump_json(indent=2))
            if not report.ok:
                raise SystemExit(1)
            return
        chat.send(prompt)
    except ModelError as error:
        raise SystemExit(str(error)) from None
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.") from None


# main entry point
if __name__ == "__main__":
    # Windows can't show every character unless it is told to use UTF-8.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not sys.stdin.isatty():
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    main()
