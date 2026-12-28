import pytest

from app import main
from models.pydantic_models import ReadFileArguments, ShellArguments, ToolCall
from services.permission_service import read_permission, shell_permission


def judge(command: str) -> str:
    return shell_permission(ShellArguments(command=command))


@pytest.mark.parametrize("command", [
    "ls", "LS -la", 'dir "my folder"', "Get-ChildItem -Recurse | Select-Object Name", "git status && git log -3",
    r"ls C:\Users", "git diff HEAD~1",
])
def test_listing_needs_no_question(command):
    assert judge(command) == "allow"


@pytest.mark.parametrize("command", [
    "", "python x.py", "lsof", "git logout", "cat .env", "Get-Content *", "grep -r KEY .",
    "ls; rm x", "ls | python -", "ls && rm x", "ls\nrm x", "ls & rm x",
    "ls > x", "ls $(rm x)", "ls `rm x`", "ls $env:SECRET", "ls {rm x}", "ls \u201d; rm x",
    "dir env:", "ls HKCU:", r"ls \\server\share", "ls //server/share", '& "ls"',
    "git diff --output=x", "git log --ou=x", "git diff --no-index a b", "git push", "git push --follow-tags",
])
def test_everything_else_is_asked_about(command):
    assert judge(command) == "ask"


@pytest.mark.parametrize("command", [
    "sudo ls", "ls; Shutdown /s", "shutdown.exe /s", "git push origin main --force", "git push -f",
    "git  reset HEAD~1 --hard", "git clean -fd", "Restart-Computer", "format D:", "echo $(ls) && git clean -fdx",
])
def test_some_things_never_run(command):
    assert judge(command) == "block"


def test_reading_is_free_only_in_the_project(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    judge_path = lambda path: read_permission(ReadFileArguments(path=str(path)))  # noqa: E731
    assert judge_path("a.txt") == judge_path(project / "src" / "a.txt") == "allow"
    assert judge_path("../a.txt") == judge_path(tmp_path / "project2" / "a.txt") == "ask"


def shell(command: str) -> ToolCall:
    return ToolCall(id=command, name="shell", arguments=ShellArguments(command=command).model_dump_json())


def test_always_covers_the_same_command_only(provider, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    answers = iter(["a", ""])
    monkeypatch.setattr("builtins.input", lambda: next(answers))
    same, other = shell("echo x >> log.txt"), shell("echo x >> other.txt")
    fake = provider([[shell("git clean -fd"), same, same, other], "ok"])
    main(["go"])
    results = [message["content"] for message in fake.requests[1]["messages"] if message["role"] == "tool"]
    assert "never allowed" in results[0] and "said no" in results[3]
    assert not (tmp_path / "other.txt").exists() and "git clean" in capsys.readouterr().out
    assert "said no" not in results[2] and next(answers, None) is None


def test_without_anybody_to_ask_the_answer_is_no(provider, monkeypatch, tmp_path):
    def nobody() -> str:
        raise EOFError

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", nobody)
    fake = provider([shell("echo x > log.txt"), "ok"])
    main(["go"])
    assert "said no" in fake.requests[1]["messages"][-1]["content"] and not (tmp_path / "log.txt").exists()
