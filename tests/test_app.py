import pytest
from pydantic import ValidationError

from app import main
from config import settings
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


def test_the_more_important_file_wins(monkeypatch, tmp_path):
    home, project = tmp_path / "home.env", tmp_path / "project.env"
    home.write_text("GEMINI_API_KEY=home-key\nMODEL_NAME=home-model\nMAX_ROUNDS=7\n")
    project.write_text("GEMINI_API_KEY=project-key\nMODEL_NAME=project-model\n")
    monkeypatch.setitem(Settings.model_config, "env_file", (home, project))
    monkeypatch.delenv("GEMINI_API_KEY")  # MODEL_NAME stays in the environment
    loaded = load_settings()
    assert loaded.GEMINI_API_KEY.get_secret_value() == "project-key"
    assert (loaded.MODEL_NAME, loaded.MAX_ROUNDS) == ("test-model", 7)


def test_another_model_for_one_run(provider, monkeypatch):
    monkeypatch.setattr(settings, "MODEL_NAME", "usual")  # puts the old value back afterwards
    fake = provider(["hi"])
    main(["--model", "other", "hello"])
    assert fake.requests[0]["model"] == "other"


def test_the_key_is_hidden_when_settings_are_printed():
    assert "test-key" not in repr(load_settings())


def test_a_wrong_role_is_refused():
    with pytest.raises(ValidationError):
        Message(role="robot", content="hi")


def test_a_provider_error_is_one_clear_line(provider):
    provider([404])
    with pytest.raises(SystemExit, match=r"refused the request \(404\): no such model"):
        main(["hi"])
