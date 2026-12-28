import subprocess
from datetime import datetime

from services.live_service import current_facts, live_message
from test_agent import always_yes, call, start  # noqa: F401
from models.pydantic_models import Message


def git(*arguments: str) -> None:
    subprocess.run(["git", *arguments], check=True, capture_output=True)


def test_time_and_git(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-b", "trunk")
    (tmp_path / "a.txt").write_text("1")
    (tmp_path / "b.txt").write_text("2")
    text = live_message().content
    assert f"{datetime.now():%d %B %Y}" in text
    assert "Git branch: trunk, with 2 changed files" in text


def test_without_git_there_is_only_the_time(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)
    assert current_facts().branch is None
    assert "Git" not in live_message().content
    monkeypatch.setenv("PATH", "")
    assert current_facts().branch is None


def test_every_request_gets_a_fresh_block_and_none_is_kept(provider):
    fake = provider([call("hi"), "done"])
    messages = [Message(role="user", content="go")]
    start(messages)
    assert len(fake.live) == 2 and all(block.startswith("<live>") for block in fake.live)
    assert "<live>" not in str(messages) and "<live>" not in str(fake.requests)
