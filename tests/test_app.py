import pytest
from pydantic import ValidationError

from app import main
from config.settings import Settings, load_settings
from models.pydantic_models import Message


def test_prompt_goes_out_and_the_answer_is_printed(provider, capsys):
    fake = provider(["hello there"])
    main(["say", "hello"])
    out = capsys.readouterr().out
    assert "hello there" in out and "[100 tokens in, 10 out]" in out
    sent = fake.requests[0]
    assert sent["model"] == "test-model"
    assert sent["messages"][0]["role"] == "system"
    assert sent["messages"][1] == {"role": "user", "content": "say hello"}


def test_a_missing_key_is_explained(monkeypatch, tmp_path):
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / "none")
    monkeypatch.delenv("MODEL_NAME")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(SystemExit, match="GEMINI_API_KEY, MODEL_NAME"):
        load_settings()


def test_the_key_is_hidden_when_settings_are_printed():
    assert "test-key" not in repr(load_settings())


def test_a_wrong_role_is_refused():
    with pytest.raises(ValidationError):
        Message(role="robot", content="hi")


def test_a_provider_error_is_one_clear_line(provider):
    provider([404])
    with pytest.raises(SystemExit, match=r"refused the request \(404\): no such model"):
        main(["hi"])
