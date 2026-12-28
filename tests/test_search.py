import subprocess

import pytest

from models.pydantic_models import FindFilesArguments, SearchArguments
from services.search_service import find_files, search
from utils.errors import ToolError


@pytest.fixture(params=[True, False], ids=["git", "no git"])
def project(request, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "src" / "a.py").write_text("import os\n\ndef area(w, h):\n    return w * h\n")
    (tmp_path / "b.txt").write_text("the AREA of a circle\n")
    (tmp_path / "node_modules" / "c.py").write_text("area\n")
    (tmp_path / ".env").write_text("area=secret\n")
    (tmp_path / "d.bin").write_bytes(b"area\0")
    if request.param:
        (tmp_path / ".gitignore").write_text("node_modules\n")
        subprocess.run(["git", "init", "-q"], check=True)
    return tmp_path


def test_search_gives_file_and_line(project):
    assert search(SearchArguments(pattern="area")).text == "src/a.py:3: def area(w, h):"
    assert search(SearchArguments(pattern="(?i)area")).text.splitlines()[0] == "b.txt:1: the AREA of a circle"
    assert search(SearchArguments(pattern="area", files="*.txt")).text == "No lines found."
    assert search(SearchArguments(pattern="area", files="src/*")).text.startswith("src/a.py:3")


def test_find_files_leaves_out_secrets_and_what_is_ignored(project):
    found = find_files(FindFilesArguments()).text.splitlines()
    assert {"src/a.py", "b.txt"} <= set(found) and not {".env", "node_modules/c.py"} & set(found)
    assert find_files(FindFilesArguments(files="*.py")).text == "src/a.py"


def test_a_cut_list_says_so(project):
    (project / "long.txt").write_text("needle\n" * 150)
    text = search(SearchArguments(pattern="needle")).text
    assert len(text.splitlines()) == 101 and "first 100 of 150 lines" in text


def test_a_wrong_pattern_is_explained(project):
    with pytest.raises(ToolError, match="not a valid regular expression"):
        search(SearchArguments(pattern="("))
