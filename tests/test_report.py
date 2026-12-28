import io
import json

import pytest

from app import main
from config import settings
from models.pydantic_models import ShellArguments, ToolCall


@pytest.fixture(autouse=True)
def in_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("nobody is there to ask"))


def shell(command: str) -> ToolCall:
    return ToolCall(id=command, name="shell", arguments=ShellArguments(command=command).model_dump_json())


def report_of(capsys) -> dict:
    return json.loads(capsys.readouterr().out)  # fails if anything else was printed


def test_the_report_has_everything(provider, capsys, tmp_path):
    provider([[shell("echo hi > made.txt"), shell("git clean -fd")], "all **done**"])
    main(["--json", "--yes", "go"])
    report = report_of(capsys)
    assert (report["ok"], report["answer"], report["error"]) == (True, "all **done**", None)
    assert [(tool["name"], tool["ok"]) for tool in report["tools"]] == [("shell", True), ("shell", False)]
    assert (tmp_path / "made.txt").exists() and "never allowed" in report["tools"][1]["result"]
    assert report["usage"] == {"prompt_tokens": 200, "completion_tokens": 20}


def test_without_yes_nothing_risky_runs(provider, capsys, tmp_path):
    provider([shell("echo hi > made.txt"), "it was refused"])
    main(["--json", "go"])
    assert "said no" in report_of(capsys)["tools"][0]["result"] and not (tmp_path / "made.txt").exists()


def test_a_failure_is_a_report_and_an_exit_code(provider, capsys, monkeypatch):
    provider([404])
    with pytest.raises(SystemExit) as stopped:
        main(["--json", "go"])
    report = report_of(capsys)
    assert stopped.value.code == 1 and not report["ok"] and "no such model" in report["error"]

    monkeypatch.setattr(settings, "MAX_ROUNDS", 1)
    provider([shell("ls")])
    with pytest.raises(SystemExit):
        main(["--json", "go"])
    assert "ran out of rounds" in report_of(capsys)["error"]


def test_a_dash_is_what_was_piped_in(provider, monkeypatch, capsys):
    fake = provider(["ok"])
    monkeypatch.setattr("sys.stdin", io.StringIO("line 1\nline 2\n"))
    main(["review this:", "-"])
    assert fake.requests[0]["messages"][-1]["content"] == "review this: line 1\nline 2\n"


def test_yes_also_works_on_the_screen(provider, tmp_path, capsys):
    provider([shell("echo hi > made.txt"), "ok"])
    main(["--yes", "go"])
    assert (tmp_path / "made.txt").exists() and "echo hi" in capsys.readouterr().out


def test_json_needs_a_prompt():
    with pytest.raises(SystemExit) as stopped:
        main(["--json"])
    assert stopped.value.code == 2
