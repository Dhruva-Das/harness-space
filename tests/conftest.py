import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
sys.path[:0] = [str(TESTS), str(TESTS.parent / "server")]

# Set before the settings are loaded. These win over .env, so tests never use your real key.
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["MODEL_NAME"] = "test-model"
os.environ["SANDBOX"] = "false"  # it makes every command slower; test_sandbox.py turns it on

from config import settings  # noqa: E402
from fake_provider import FakeProvider  # noqa: E402
from services.seen_service import seen_files  # noqa: E402


@pytest.fixture(autouse=True)
def empty_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The tests must not depend on what is in your real home folder."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", lambda: home)
    return home


@pytest.fixture(autouse=True)
def nothing_seen() -> None:
    """Every test starts with a model that has not read any file."""
    seen_files.forget_all()


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[list], FakeProvider]]:
    """provider(["answer", ...]) starts a fake provider and points the settings at it."""
    running = []

    def start(answers: list) -> FakeProvider:
        fake = FakeProvider(answers)
        running.append(fake)
        monkeypatch.setattr(settings, "MODEL_BASE_URL", fake.url)
        return fake

    yield start
    for fake in running:
        fake.close()
