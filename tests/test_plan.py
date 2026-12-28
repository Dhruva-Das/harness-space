import pytest

from app import main
from models.pydantic_models import Message, PlanStep, ToolCall
from services.plan_service import current_plan
from test_chat import talk  # noqa: F401


@pytest.fixture(autouse=True)
def in_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def plan(arguments: str, number: int = 1) -> ToolCall:
    return ToolCall(id=f"plan-{number}", name="update_plan", arguments=arguments)


BAKE = plan('{"steps": [{"text": "mix", "status": "done"}, {"text": "bake", "status": "doing"}, {"text": "eat"}]}')
FINISHED = plan('{"steps": [{"text": "mix", "status": "done"}]}', 2)
SHOWN = "Your plan:\n[x] mix\n[>] bake\n[ ] eat\n</live>"


def test_the_plan_is_repeated_until_it_is_finished(provider, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("a plan needs no permission"))
    fake = provider([BAKE, FINISHED, "done"])
    main(["make bread"])
    assert "Your plan" not in fake.live[0]
    assert fake.live[1].endswith(SHOWN)
    assert "Your plan" not in fake.live[2]
    assert "[>] bake" in capsys.readouterr().out
    assert set(fake.requests[2]["messages"][-1]) == {"role", "content", "tool_call_id"}  # our own notes stay here


@pytest.mark.parametrize("wrong", ['{"steps": [{"text": "x", "status": "maybe"}]}', '{"steps": [{"text": ""}]}', "{"])
def test_a_wrong_update_keeps_the_old_plan(provider, wrong):
    fake = provider([BAKE, plan(wrong, 2), "ok"])
    main(["make bread"])
    assert "Wrong arguments" in fake.requests[2]["messages"][-1]["content"]
    assert fake.live[2].endswith(SHOWN)


def test_the_plan_belongs_to_its_chat(provider, talk):  # noqa: F811
    fake = provider([BAKE, "started", "a", "b", "c", "d"])
    talk("make bread", "/exit")
    main(["--resume", "go on"])
    assert fake.live[2].endswith(SHOWN)
    talk("something new")
    assert "Your plan" not in fake.live[3]


def test_a_rewind_brings_back_the_plan_from_then(provider, talk):  # noqa: F811
    fake = provider([BAKE, "started", plan('{"steps": []}', 2), "dropped", "a", "b"])
    talk("make bread", "forget the plan", "/rewind", "2", "go on", "/rewind", "1", "hello")
    assert "Your plan" not in fake.live[3]
    assert fake.live[4].endswith(SHOWN)
    assert "Your plan" not in fake.live[5]


def test_only_a_result_counts_as_a_plan():
    asked = Message(role="assistant", content="", tool_calls=[BAKE])
    assert current_plan([asked, Message(role="tool", content="interrupted", tool_call_id="plan-1")]) == []
    step = PlanStep(text="mix")
    assert current_plan([Message(role="tool", content="", plan=[step]), asked]) == [step]
