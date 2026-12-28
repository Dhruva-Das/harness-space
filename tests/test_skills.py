import pytest

from app import main
from models.pydantic_models import OpenSkillArguments, ToolCall
from services.skill_service import find_skills, open_skill


@pytest.fixture(autouse=True)
def in_a_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def write_skill(place, folder: str, text: str) -> None:
    file = place / ".hspace" / "skills" / folder / "SKILL.md"
    file.parent.mkdir(parents=True)
    file.write_text(text, encoding="utf-8")


def skill(name: str, instructions: str = "Do it well.") -> str:
    return f"---\nname: {name}\ndescription: About {name}\n---\n{instructions}\n"


def test_the_project_wins_over_the_home_folder(tmp_path, empty_home):
    write_skill(empty_home, "a", skill("cook", "At home."))
    write_skill(empty_home, "b", skill("paint"))
    write_skill(tmp_path, "c", skill("cook", "In the project."))
    assert sorted(found.name for found in find_skills().skills) == ["cook", "paint"]
    assert "In the project." in open_skill(OpenSkillArguments(name="cook")).text


@pytest.mark.parametrize("text, problem", [
    ("just text", "needs a header"),
    ("---\nname: x\n---\nDo it.", "missing or wrong: description"),
    ("---\nname: x\ndescription: a: b\n---\nDo it.", "mapping values are not allowed"),
    ("---\nonly words\n---\nDo it.", "needs a name and a description"),
])
def test_a_broken_skill_is_reported_and_skipped(tmp_path, text, problem):
    write_skill(tmp_path, "bad", text)
    write_skill(tmp_path, "good", skill("good"))
    search = find_skills()
    assert [found.name for found in search.skills] == ["good"]
    assert len(search.problems) == 1 and problem in search.problems[0]


def test_an_unknown_name_is_explained(tmp_path):
    write_skill(tmp_path, "a", skill("cook"))
    result = open_skill(OpenSkillArguments(name="fly"))
    assert not result.ok and "There are: cook" in result.text


def test_instructions_are_sent_only_after_the_model_opens_them(provider, monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda: "y")
    write_skill(tmp_path, "a", skill("cook", "Use salt."))
    fake = provider([ToolCall(id="1", name="open_skill", arguments='{"name": "cook"}'), "ok"])
    main(["cook something"])
    first, second = (request["messages"] for request in fake.requests)
    assert "Skills are instructions" in first[0]["content"] and "- cook: About cook" in first[0]["content"]
    assert "Use salt." not in str(first)
    assert "Use salt." in second[-1]["content"]


def test_without_skills_the_model_hears_nothing_about_them(provider):
    fake = provider(["hi"])
    main(["hi"])
    assert "Skills are instructions" not in fake.requests[0]["messages"][0]["content"]
    assert "open_skill" not in str(fake.requests[0]["tools"])
