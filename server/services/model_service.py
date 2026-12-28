from openai import APIError, APIStatusError, OpenAI, omit

from config import settings
from models.pydantic_models import Message, Reply, ToolCall, Usage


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


def ask_model(messages: list[Message], tools: list[dict]) -> Reply:
    """
    Send the conversation to the model and return its reply.

    `tools` tells the model what it may ask for.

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
            messages=[message.for_provider() for message in messages],
            tools=tools or omit,
        )
    except APIError as error:
        raise ModelError(explain(error)) from error

    usage = Usage()
    if response.usage:
        usage = Usage(
            prompt_tokens=response.usage.prompt_tokens or 0,
            completion_tokens=response.usage.completion_tokens or 0,
        )

    message = response.choices[0].message
    calls = [
        ToolCall(
            id=call.id,
            name=call.function.name,
            arguments=call.function.arguments,
            extra_content=getattr(call, "extra_content", None),
        )
        for call in message.tool_calls or []
    ]
    return Reply(text=message.content or "", tool_calls=calls, usage=usage)
