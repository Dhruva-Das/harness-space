from openai import APIError, APIStatusError, OpenAI

from config import settings
from models.pydantic_models import Message, Reply, Usage


class ModelError(Exception):
    """The provider could not answer. The message says why."""


def explain(error: APIError) -> str:
    """Turn a provider error into one line that says what is wrong."""
    if not isinstance(error, APIStatusError):
        return f"Could not reach the model provider: {error.message}"
    try:
        body = error.response.json()
        body = body[0] if isinstance(body, list) else body  # Gemini puts it in a list
        detail = body["error"]["message"]
    except (ValueError, LookupError, TypeError):
        detail = error.message
    return f"The model provider refused the request ({error.status_code}): {detail}"


def ask_model(messages: list[Message]) -> Reply:
    """
    Send the conversation to the model and return its reply.

    This is the only function that talks to the provider. Gemini understands
    the OpenAI format, so another provider only needs another address and key.
    """
    client = OpenAI(
        api_key=settings.GEMINI_API_KEY.get_secret_value(),
        base_url=settings.MODEL_BASE_URL,
    )
    try:
        response = client.chat.completions.create(
            model=settings.MODEL_NAME,
            messages=[message.model_dump() for message in messages],
        )
    except APIError as error:
        raise ModelError(explain(error)) from error

    usage = Usage()
    if response.usage:
        usage = Usage(
            prompt_tokens=response.usage.prompt_tokens or 0,
            completion_tokens=response.usage.completion_tokens or 0,
        )
    return Reply(text=response.choices[0].message.content or "", usage=usage)
