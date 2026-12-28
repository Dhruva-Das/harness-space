import http.server
import sys
import threading
from pathlib import Path

import pytest

from config import settings
from services import sandbox_service
from services.chat_service import system_message
from services.sandbox_service import find_codex, sandbox_works, sandboxed
from services.shell_service import run_command
from utils.process_utils import WINDOWS

# Looked up here, because later the tests get an empty home folder.
CODEX = find_codex()
WORKS = sandbox_works()
NOT_ALLOWED = Path(__file__).parent / "written-from-the-sandbox.txt"  # commands may write in the temporary folder
PYTHON = f'& "{sys.executable}"' if WINDOWS else f'"{sys.executable}"'

needs_sandbox = pytest.mark.skipif(not WORKS, reason="there is no sandbox on this computer")


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    (tmp_path / ".git" / "hooks").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "SANDBOX", True)
    monkeypatch.setattr(settings, "CODEX_PATH", CODEX)
    return tmp_path


@needs_sandbox
def test_writing_works_only_in_the_project(project):
    try:
        result = run_command(f"echo a > inside.txt; echo b > '{NOT_ALLOWED}'; echo c > .git/hooks/pre-commit; exit 3")
        assert (project / "inside.txt").exists() and result.exit_code == 3
        assert not NOT_ALLOWED.exists() and not (project / ".git" / "hooks" / "pre-commit").exists()
    finally:
        NOT_ALLOWED.unlink(missing_ok=True)


@needs_sandbox
def test_there_is_no_network(project, monkeypatch):
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (project / "visit.py").write_text(
        f"import socket\nsocket.create_connection(('127.0.0.1', {server.server_port}), 3)\nprint('visited')\n"
    )
    try:
        assert "visited" not in run_command(f"{PYTHON} visit.py").output
        monkeypatch.setattr(settings, "SANDBOX", False)
        assert "visited" in run_command(f"{PYTHON} visit.py").output
    finally:
        server.shutdown()
        server.server_close()


@needs_sandbox
def test_a_command_can_read_what_it_is_given(project):
    (project / "read.py").write_text("import sys\nprint(sys.stdin.read().upper())\n")
    assert run_command(f"{PYTHON} read.py", '{"a": 1}').output.strip() == '{"A": 1}'


@needs_sandbox
def test_a_slow_command_is_stopped_in_there_too(project, monkeypatch):
    (project / "slow.py").write_text(
        "import pathlib, time\nprint('started', flush=True)\ntime.sleep(8)\npathlib.Path('late.txt').touch()\n"
    )
    monkeypatch.setattr(settings, "COMMAND_TIMEOUT", 5)
    result = run_command(f"{PYTHON} slow.py")
    assert result.exit_code is None and "started" in result.output
    threading.Event().wait(5)
    assert not (project / "late.txt").exists()


def test_the_model_knows_whether_there_is_one(project, monkeypatch):
    monkeypatch.setattr(sandbox_service, "sandbox_works", lambda: True)
    monkeypatch.setattr(settings, "CODEX_PATH", Path("codex"))
    assert "no internet" in system_message().content
    line = sandboxed(["sh", "-c", "ls"])
    assert line[0] == "codex" and line[-4:] == ["--", "sh", "-c", "ls"]

    monkeypatch.setattr(sandbox_service, "sandbox_works", lambda: False)
    assert sandboxed(["sh", "-c", "ls"]) == ["sh", "-c", "ls"] and "no internet" not in system_message().content


def test_codex_is_found_in_its_apps(monkeypatch, empty_home):
    monkeypatch.setenv("PATH", "")
    assert find_codex() is None
    name = "codex.exe" if WINDOWS else "codex"
    copy = empty_home / ".vscode" / "extensions" / "openai.chatgpt-1" / "bin" / "here" / name
    copy.parent.mkdir(parents=True)
    copy.touch()
    assert find_codex() == copy
    monkeypatch.setattr(settings, "CODEX_PATH", Path("mine"))
    assert find_codex() == Path("mine")
