import pytest

from app import main
from models.pydantic_models import EditFileArguments, ToolCall, WriteFileArguments
from services.write_service import difference, edit_file, plan_edit, plan_write, write_file
from utils.errors import ToolError


def edit(path, old_text: str, new_text: str, **more: bool) -> EditFileArguments:
    return EditFileArguments(path=str(path), old_text=old_text, new_text=new_text, **more)


def test_write_creates_folders_and_replaces(tmp_path):
    file = tmp_path / "new" / "folder" / "a.txt"
    assert "Created" in write_file(WriteFileArguments(path=str(file), content="one\n")).text
    assert "Replaced" in write_file(WriteFileArguments(path=str(file), content="two\n")).text
    assert file.read_bytes() == b"two\n"


def test_edit_changes_one_place_and_keeps_windows_line_endings(tmp_path):
    file = tmp_path / "a.txt"
    file.write_bytes(b"one\r\ntwo\r\nthree\r\n")
    edit_file(edit(file, "one\ntwo", "1\n2"))
    assert file.read_bytes() == b"1\r\n2\r\nthree\r\n"


@pytest.mark.parametrize("old, new, reason", [
    ("missing", "x", "not in the file"),
    ("same", "x", "in the file 2 times"),
    ("only", "only", "nothing to change"),
])
def test_an_unclear_edit_changes_nothing(tmp_path, old, new, reason):
    file = tmp_path / "a.txt"
    file.write_text("same same only")
    with pytest.raises(ToolError, match=reason):
        edit_file(edit(file, old, new))
    assert file.read_text() == "same same only"


def test_replace_all(tmp_path):
    file = tmp_path / "a.txt"
    file.write_text("same same only")
    edit_file(edit(file, "same", "new", replace_all=True))
    assert file.read_text() == "new new only"


@pytest.mark.parametrize("name, reason", [
    (".env", "holds secrets"), (".", "is a folder"), ("old.txt", "not UTF-8"), ("gone.txt", "does not exist"),
])
def test_files_that_can_not_be_edited(tmp_path, name, reason):
    (tmp_path / ".env").write_text("KEY=1")
    (tmp_path / "old.txt").write_bytes("café".encode("latin-1"))
    with pytest.raises(ToolError, match=reason):
        plan_edit(edit(tmp_path / name, "a", "b"))


def test_the_difference_shows_only_what_changes(tmp_path):
    file = tmp_path / "a.txt"
    file.write_text("\n".join("abcdefghij"))
    lines = difference(plan_edit(edit(file, "e", "E"))).splitlines()
    assert lines == [f"change {file}", "@@ -3,5 +3,5 @@", " c", " d", "-e", "+E", " f", " g"]
    new = plan_write(WriteFileArguments(path=str(tmp_path / "b.txt"), content="hi"))
    assert difference(new).splitlines()[0].startswith("new file") and "+hi" in difference(new)


@pytest.mark.parametrize("answer, content", [("y", "x = 2"), ("n", "x = 1")])
def test_the_user_sees_the_change_and_decides(provider, capsys, monkeypatch, tmp_path, answer, content):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: answer)
    (tmp_path / "a.py").write_text("x = 1")
    arguments = edit("a.py", "x = 1", "x = 2").model_dump_json()
    provider([ToolCall(id="1", name="edit_file", arguments=arguments), "ok"])
    main(["change x"])
    out = capsys.readouterr().out
    assert "-x = 1\n+x = 2\n" in out and (tmp_path / "a.py").read_text() == content


def test_an_edit_that_can_not_work_is_not_asked_about(provider, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("the user was asked"))
    (tmp_path / "a.py").write_text("x = 1")
    arguments = edit("a.py", "y = 1", "y = 2").model_dump_json()
    fake = provider([ToolCall(id="1", name="edit_file", arguments=arguments), "ok"])
    main(["change y"])
    assert "Read the file again" in fake.requests[1]["messages"][-1]["content"]
