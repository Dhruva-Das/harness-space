import pytest

from app import main
from config import settings
from models.pydantic_models import ToolCall, WriteFileArguments
from services.seen_service import seen_files


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: "y")
    (tmp_path / "a.txt").write_text("the answer is 42")
    return tmp_path


EXPLORE = ToolCall(id="e", name="explore", arguments='{"question": "what is the answer?"}')
READ = ToolCall(id="r", name="read_file", arguments='{"path": "a.txt"}')


def test_only_the_report_comes_back(provider, capsys):
    fake = provider([EXPLORE, READ, "It is 42, a.txt:1", "42"])
    main(["find the answer"])
    inside, last = fake.requests[2], fake.requests[3]
    assert "the answer is 42" in str(inside) and "find the answer" not in str(inside)
    assert last["messages"][-1]["content"] == "It is 42, a.txt:1" and "the answer is 42" not in str(last)
    assert [tool["function"]["name"] for tool in inside["tools"]] == ["find_files", "search", "read_file"]
    out = capsys.readouterr().out
    assert ". read_file" in out and "[400 tokens in, 40 out]" in out  # the explorer's tokens count too


def test_what_the_explorer_read_the_main_agent_has_not(provider, project):
    write = WriteFileArguments(path="a.txt", content="gone").model_dump_json()
    fake = provider([EXPLORE, READ, "42", ToolCall(id="w", name="write_file", arguments=write), "ok"])
    main(["go"])
    assert "Read it first" in fake.requests[4]["messages"][-1]["content"]
    assert (project / "a.txt").read_text() == "the answer is 42" and not seen_files.fingerprints


def test_it_has_to_report_when_its_rounds_are_over(provider, monkeypatch):
    monkeypatch.setattr(settings, "EXPLORE_ROUNDS", 2)
    fake = provider([EXPLORE, READ, READ, "so far: 42", "ok"])
    main(["go"])
    assert "Stop looking" in fake.requests[3]["messages"][-1]["content"] and "tools" not in fake.requests[3]
    assert fake.requests[4]["messages"][-1]["content"] == "so far: 42"
