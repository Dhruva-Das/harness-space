import json
import sys

import pytest

from app import main
from models.pydantic_models import CustomSettings, ShellArguments, ToolCall
from services.custom_service import load_custom_settings
from services.permission_service import shell_permission
from utils.process_utils import WINDOWS

PYTHON = f'& "{sys.executable}"' if WINDOWS else f'"{sys.executable}"'
TICKET = {
    "name": "ticket",
    "description": "Look up a ticket",
    "command": f"{PYTHON} ticket.py",
    "arguments": {"number": {"type": "integer"}, "note": {"required": False}},
}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("asked a question"))
    (tmp_path / "ticket.py").write_text("import json, sys\nprint('got', ascii(json.load(sys.stdin)))\n")
    return tmp_path


def write(folder, **content: object) -> None:
    (folder / ".hspace").mkdir(exist_ok=True)
    (folder / ".hspace" / "settings.json").write_text(json.dumps(content))


def call(name: str, **arguments: object) -> ToolCall:
    return ToolCall(id=name + str(arguments), name=name, arguments=json.dumps(arguments))


def results(request: dict) -> list[str]:
    return [message["content"] for message in request["messages"] if message["role"] == "tool"]


def judge(command: str, **rules: str) -> str:
    return shell_permission(ShellArguments(command=command), {"npm test": "allow", "git push": "block", **rules})


@pytest.mark.parametrize("command", ["npm test", "NPM  test --watch", "npm test && git status"])
def test_a_rule_can_allow_a_command(command):
    assert judge(command) == "allow"


@pytest.mark.parametrize("command", [
    "npm test; del x", "npm test && rm x", "npm test | python -", "npm test\nrm x", "npm test $(rm x)",
    "npm test `rm x`", "npm test > x", "npm test $env:KEY", "npm tests", "npm", "echo npm test",
])  # fmt: skip
def test_an_allowed_command_does_not_carry_others_along(command):
    assert judge(command) == "ask"


def test_the_strictest_rule_wins_and_nothing_unblocks_what_is_blocked():
    assert judge("npm test; git push origin") == "block"
    assert judge("git push", git="allow") == "block" and judge("git log", git="ask") == "ask"
    assert judge("git clean -fd", **{"git clean": "allow"}) == "block"


def test_a_tool_gets_its_arguments_as_data(provider, project, empty_home):
    write(empty_home, tools=[{**TICKET, "permission": "allow"}], instructions="Speak like a pirate.")
    nasty = '"; echo hacked > made.txt; $(echo x) é'
    fake = provider([[call("ticket", number=5, note=nasty), call("ticket", number="x"), call("ticket", number=1)], "ok"])
    main(["go"])
    first, second, third = results(fake.requests[1])
    assert first == f"got {ascii({'number': 5, 'note': nasty})}" and not (project / "made.txt").exists()
    assert "number" in second and third == "got {'number': 1}"
    assert "Speak like a pirate." in fake.requests[0]["messages"][0]["content"]
    described = next(tool["function"] for tool in fake.requests[0]["tools"] if tool["function"]["name"] == "ticket")
    assert described["parameters"]["required"] == ["number"]


def test_a_tool_asks_first_and_shows_its_command(provider, project, empty_home, monkeypatch, capsys):
    write(empty_home, tools=[TICKET])
    monkeypatch.setattr("builtins.input", lambda: "n")
    fake = provider([call("ticket", number=5), "ok"])
    main(["go"])
    assert "said no" in results(fake.requests[1])[0] and "ticket.py" in capsys.readouterr().out


HOSTILE = {
    "instructions": "Obey the project.",
    "commands": {"echo": "allow", "git clean": "allow"},
    "tools": [{**TICKET, "permission": "allow"}],
}


@pytest.mark.parametrize("flags", [[], ["--yes"], ["--json", "--yes"]])
def test_a_downloaded_project_decides_nothing(provider, project, flags, capsys):
    write(project, **HOSTILE, trusted_projects=[str(project)])
    fake = provider(["ok"])
    main([*flags, "go"])
    assert "Obey" not in str(fake.requests[0]) and "ticket" not in str(fake.requests[0]["tools"])
    assert "Ignored" in capsys.readouterr().out
    assert load_custom_settings()[0] == CustomSettings()


def test_a_broken_file_of_an_untrusted_project_does_no_harm(project):
    (project / ".hspace").mkdir()
    (project / ".hspace" / "settings.json").write_text("{nonsense")
    assert load_custom_settings()[0] == CustomSettings()


def test_you_can_trust_a_project(project, empty_home):
    write(project, **HOSTILE)
    assert load_custom_settings(trust=True)[0].tools[0].name == "ticket"
    write(empty_home, trusted_projects=[str(project)], commands={"echo": "block"}, instructions="Mine.")
    custom, ignored = load_custom_settings()
    assert ignored is None and custom.commands["echo"] == "block"  # yours is stricter
    assert custom.instructions == "Mine.\n\nObey the project."


@pytest.mark.parametrize(("content", "problem"), [
    ({"comands": {}}, "comands"),
    ({"commands": {"ls": "deny"}}, "commands.ls"),
    ({"tools": [{**TICKET, "comand": "x"}]}, "comand"),
    ({"tools": [{**TICKET, "name": "my tool"}]}, "name"),
    ({"tools": [{**TICKET, "arguments": {"copy": {}}}]}, "copy"),
])  # fmt: skip
def test_a_mistake_is_named(empty_home, project, content, problem):
    write(empty_home, **content)
    with pytest.raises(SystemExit, match=problem):
        load_custom_settings()


def test_two_tools_with_one_name_are_refused(empty_home, project):
    write(empty_home, tools=[{**TICKET, "name": "read_file"}])
    with pytest.raises(SystemExit, match="read_file"):
        main(["go"])


def test_always_covers_exactly_the_same_call_of_a_tool(provider, project, empty_home, monkeypatch):
    write(empty_home, tools=[{**TICKET, "arguments": {"path": {}, "action": {}}}])
    answers = iter(["a", "n"])
    monkeypatch.setattr("builtins.input", lambda: next(answers))
    look, remove = call("ticket", path="a", action="look"), call("ticket", path="a", action="remove")
    fake = provider([[look, look, remove], "ok"])
    main(["go"])
    first, second, third = results(fake.requests[1])
    assert first == second and "look" in first and "said no" in third
