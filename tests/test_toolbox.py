import pytest
from pydantic import BaseModel, Field

from models.pydantic_models import Tool, ToolCall, ToolResult
from services.toolbox import Toolbox


class AddArguments(BaseModel):
    a: int = Field(description="First number")
    b: int


def add(arguments: AddArguments) -> ToolResult:
    if arguments.a == 13:
        raise RuntimeError("unlucky")
    return ToolResult(text=str(arguments.a + arguments.b))


toolbox = Toolbox([Tool(name="add", description="Add two numbers", arguments=AddArguments, run=add)])


def call(arguments: str, name: str = "add") -> ToolCall:
    return ToolCall(id="1", name=name, arguments=arguments)


def yes(tool: Tool, arguments: BaseModel) -> bool:
    return True


def test_the_model_is_told_what_to_send():
    function = toolbox.definitions()[0]["function"]
    assert (function["name"], function["description"]) == ("add", "Add two numbers")
    assert function["parameters"]["required"] == ["a", "b"]
    assert function["parameters"]["properties"]["a"]["description"] == "First number"


def test_a_good_call_runs():
    assert toolbox.run(call('{"a": 2, "b": 3}'), yes) == ToolResult(text="5", ok=True)


@pytest.mark.parametrize("bad, reason", [
    (call("{}", name="fly"), "no tool called fly. You have: add"),
    (call('{"a": 1}'), "b: Field required"),
    (call('{"a": "x", "b": "y"}'), "a: Input should be a valid integer"),
    (call("{oops"), "Invalid JSON"),
    (call('{"a": 13, "b": 1}'), "RuntimeError: unlucky"),
])
def test_every_failure_is_a_result_the_model_can_read(bad, reason):
    result = toolbox.run(bad, yes)
    assert not result.ok and reason in result.text


def test_a_no_stops_it_and_a_broken_call_is_never_asked_about():
    asked = []

    def no(tool: Tool, arguments: BaseModel) -> bool:
        asked.append(arguments)
        return False

    assert "said no" in toolbox.run(call('{"a": 2, "b": 3}'), no).text
    toolbox.run(call("{}"), no)
    assert asked == [AddArguments(a=2, b=3)]
