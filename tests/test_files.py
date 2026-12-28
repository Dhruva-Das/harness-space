import pytest

from app import main
from models.pydantic_models import ReadFileArguments, ToolCall
from services.file_service import read_file


def test_a_long_file_comes_in_pages(tmp_path):
    file = tmp_path / "long.txt"
    file.write_text("\n".join(f"line {number}" for number in range(1, 1001)))
    first = read_file(ReadFileArguments(path=str(file)))
    assert first.text.startswith("    1  line 1\n    2  line 2\n")
    assert first.text.endswith("  400  line 400\n[lines 1 to 400 of 1000; go on with start_line=401]")
    last = read_file(ReadFileArguments(path=str(file), start_line=999, line_count=50))
    assert last.text == "  999  line 999\n 1000  line 1000"


def test_a_very_long_line_is_cut(tmp_path):
    file = tmp_path / "minified.js"
    file.write_text("x" * 5000)
    assert read_file(ReadFileArguments(path=str(file))).text.endswith("x [3000 more characters]")


def test_windows_line_endings_do_not_reach_the_model(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"one\r\ntwo\r\n")
    assert read_file(ReadFileArguments(path=str(tmp_path / "a.txt"))).text == "    1  one\n    2  two"


@pytest.mark.parametrize("name, start_line, reason", [
    ("missing.txt", 1, "does not exist"),
    (".", 1, "is a folder"),
    ("image.png", 1, "not a text file"),
    ("short.txt", 5, "only 1 lines"),
    (".env", 1, "holds secrets"),
    (".env.local", 1, "holds secrets"),
])
def test_what_can_not_be_read_is_explained(tmp_path, name, start_line, reason):
    (tmp_path / "image.png").write_bytes(b"\x89PNG\0\0")
    (tmp_path / "short.txt").write_text("hi")
    (tmp_path / ".env").write_text("KEY=very-secret")
    result = read_file(ReadFileArguments(path=str(tmp_path / name), start_line=start_line))
    assert not result.ok and reason in result.text and "very-secret" not in result.text


def test_the_model_can_use_it(provider, capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: "y")
    (tmp_path / "notes.txt").write_text("remember the milk")
    fake = provider([ToolCall(id="1", name="read_file", arguments='{"path": "notes.txt"}'), "ok"])
    main(["what do my notes say?"])
    assert "remember the milk" in capsys.readouterr().out
    assert [tool["function"]["name"] for tool in fake.requests[0]["tools"]] == [
        "shell", "read_file", "find_files", "search", "explore", "write_file", "edit_file", "update_plan",
    ]
