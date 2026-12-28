from pathlib import Path

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER = Path(__file__).resolve().parent.parent

# Where settings can be, least important first: a value in a later file wins, and an
# environment variable wins over both. The .env of the project you are working in is
# not one of them, because that file belongs to that project.
ENV_FILES = (Path.home() / ".hspace" / ".env", SERVER.parent / ".env")


class Settings(BaseSettings):
    """Everything that can be configured. Values come from the environment or the .env files."""

    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    # Model configuration
    GEMINI_API_KEY: SecretStr = Field(min_length=1, description="Gemini API key")
    MODEL_NAME: str = Field(min_length=1, description="Model that answers")
    MODEL_BASE_URL: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta/openai/",
        description="Address of the model provider",
    )

    # Shell configuration
    COMMAND_TIMEOUT: float = Field(default=60, gt=0, description="Seconds a command may take")
    SANDBOX: bool = Field(default=True, description="Run commands in a sandbox, if there is one")
    CODEX_PATH: Path | None = Field(default=None, description="The Codex program, if it isn't found by itself")

    # Agent configuration
    MAX_ROUNDS: int = Field(default=30, ge=1, description="Model requests for one task")
    EXPLORE_ROUNDS: int = Field(default=15, ge=1, description="Model requests for one question to the explorer")
    MAX_CONTEXT: int = Field(
        default=100_000, ge=1000, description="Tokens in a request before older messages become a summary"
    )
    MAX_RESULT_LENGTH: int = Field(
        default=20_000, ge=1000, description="Characters of one tool result the model gets"
    )

    # Prompt configuration
    PROMPT_PATH: Path = SERVER / "prompts" / "prompt.txt"
    EXPLORE_PROMPT_PATH: Path = SERVER / "prompts" / "explore.txt"


def load_settings() -> Settings:
    """Read the settings, or stop with a message that says what to fix."""
    try:
        return Settings()
    except ValidationError as error:
        names = ", ".join(str(problem["loc"][0]) for problem in error.errors())
        places = " or ".join(str(file) for file in ENV_FILES)
        raise SystemExit(f"Missing or wrong: {names}\nPut it in {places}") from None


settings = load_settings()
