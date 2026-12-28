from pathlib import Path

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Everything that can be configured. Values come from the environment or the .env file."""

    model_config = SettingsConfigDict(env_file=SERVER.parent / ".env", extra="ignore")

    # Model configuration
    GEMINI_API_KEY: SecretStr = Field(min_length=1, description="Gemini API key")
    MODEL_NAME: str = Field(min_length=1, description="Model that answers")
    MODEL_BASE_URL: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta/openai/",
        description="Address of the model provider",
    )

    # Shell configuration
    COMMAND_TIMEOUT: float = Field(default=60, gt=0, description="Seconds a command may take")

    # Agent configuration
    MAX_ROUNDS: int = Field(default=30, ge=1, description="Model requests for one task")
    MAX_RESULT_LENGTH: int = Field(
        default=20_000, ge=1000, description="Characters of one tool result the model gets"
    )

    # Prompt configuration
    PROMPT_PATH: Path = SERVER / "prompts" / "prompt.txt"


def load_settings() -> Settings:
    """Read the settings, or stop with a message that says what to fix."""
    try:
        return Settings()
    except ValidationError as error:
        names = ", ".join(str(problem["loc"][0]) for problem in error.errors())
        raise SystemExit(f"Missing or wrong in your .env file: {names}") from None


settings = load_settings()
