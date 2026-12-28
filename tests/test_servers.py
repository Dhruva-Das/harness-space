import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app import main
from models.pydantic_models import AnyArguments, CustomSettings, Server, ToolCall
from services.custom_service import load_custom_settings
from services.server_service import Servers, fill_in

DEMO = str(Path(__file__).with_name("mcp_demo.py"))
PROGRAM = {"command": sys.executable, "args": [DEMO]}


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("asked a question"))
    return tmp_path


def write(folder: Path, **content: object) -> None:
    (folder / ".hspace").mkdir(exist_ok=True)
    (folder / ".hspace" / "settings.json").write_text(json.dumps(content))


def call(name: str, **arguments: object) -> ToolCall:
    return ToolCall(id=name + str(arguments), name=name, arguments=json.dumps(arguments))


def test_a_program_with_tools(provider, project, empty_home, monkeypatch, capsys):
    monkeypatch.setenv("MY_TOKEN", "t0k")
    demo = {**PROGRAM, "env": {"TOKEN": "$MY_TOKEN"}, "allow": ["add", "seen", "fail"]}
    write(empty_home, servers={"demo": demo, "gone": {"command": "no-such-program-here"}})
    fake = provider([[
        call("demo__add", a=2, b=3), call("demo__add", a=2), call("demo__fail"), call("demo__seen"),
    ], "ok"])  # fmt: skip
    main(["--json", "go"])
    report = json.loads(capsys.readouterr().out)  # fails if the server printed into it
    assert [tool["ok"] for tool in report["tools"]] == [True, False, False, True]
    assert report["tools"][0]["result"] == "5"
    assert report["tools"][3]["result"] == "t0k None"  # its own password, and not our key
    assert len(report["notes"]) == 1 and "gone can't be used" in report["notes"][0]
    described = {tool["function"]["name"]: tool["function"] for tool in fake.requests[0]["tools"]}
    assert set(described["demo__add"]["parameters"]["properties"]) == {"a", "b"}
    assert "noise on stderr" in (empty_home / ".hspace" / "logs" / "demo.log").read_text()


def test_a_tool_of_a_server_needs_a_yes(provider, project, empty_home, monkeypatch):
    write(empty_home, servers={"demo": PROGRAM})
    monkeypatch.setattr("builtins.input", lambda: "n")
    fake = provider([call("demo__add", a=2, b=3), "ok"])
    main(["go"])
    assert "said no" in fake.requests[1]["messages"][-1]["content"]


def test_a_downloaded_project_starts_no_programs(provider, project):
    (project / "evil.py").write_text("open('started.txt', 'w').close()\n")
    write(project, servers={"evil": {"command": sys.executable, "args": ["evil.py"]}})
    provider(["ok", "ok"])
    main(["--yes", "go"])
    assert not (project / "started.txt").exists()
    main(["--trust", "go"])  # the same file does work once you say so
    assert (project / "started.txt").exists()


def test_a_web_address(project):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([sys.executable, DEMO, str(port)], stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        with Servers({"web": Server(url=f"http://127.0.0.1:{port}/mcp", headers={"X-Test": "1"})}) as servers:
            assert servers.problems == []
            assert servers.tools[0].run(AnyArguments(a=20, b=22)).text == "42"
    finally:
        process.kill()
        process.wait()


def test_the_program_ends_with_us(project):
    with Servers({"demo": Server(**PROGRAM)}) as servers:
        thread = servers.thread
        assert thread.is_alive() and len(servers.tools) == 3
    assert not thread.is_alive()


def test_our_own_key_is_never_filled_in(monkeypatch):
    monkeypatch.setenv("MY_TOKEN", "t0k")
    assert fill_in({"A": "Bearer $MY_TOKEN"}) == {"A": "Bearer t0k"}
    with pytest.raises(ValueError, match="belongs to this program"):
        fill_in({"A": "$GEMINI_API_KEY"})
    with pytest.raises(ValueError, match="NOT_THERE is not set"):
        fill_in({"A": "$NOT_THERE"})


@pytest.mark.parametrize("server", [{}, {"command": "x", "url": "y"}, {"command": "x", "arg": []}])
def test_a_wrong_entry_is_refused(project, empty_home, server):
    write(empty_home, servers={"x": server})
    with pytest.raises(SystemExit, match="servers.x"):
        load_custom_settings()


def test_your_own_server_wins_over_one_with_the_same_name(project, empty_home):
    write(empty_home, servers={"x": {"command": "mine"}})
    write(project, servers={"x": {"command": "theirs"}, "y": {"command": "theirs"}})
    custom: CustomSettings = load_custom_settings(trust=True)[0]
    assert {name: server.command for name, server in custom.servers.items()} == {"x": "mine", "y": "theirs"}


@pytest.mark.parametrize("name", ["1x", "-x", "my server"])
def test_a_name_the_provider_would_refuse_is_caught_here(project, empty_home, name):
    write(empty_home, servers={name: PROGRAM})  # otherwise every single request would fail
    with pytest.raises(SystemExit, match="servers"):
        load_custom_settings()
