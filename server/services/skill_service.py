import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from models.pydantic_models import OpenSkillArguments, Skill, SkillSearch, Tool, ToolResult

SKILL_FILE = re.compile(r"\A---\n(?P<header>.*?)\n---\n(?P<instructions>.*)\Z", re.DOTALL)


def find_skills() -> SkillSearch:
    """
    Look for skills in the current project and in the user's home folder.

    A skill is a folder in .hspace/skills with a SKILL.md file. The project's
    own skill wins when both places have one with the same name.
    """
    found: dict[str, Skill] = {}
    problems = []
    for place in (Path.home(), Path.cwd()):
        for file in sorted(place.glob(".hspace/skills/*/SKILL.md")):
            try:
                skill = read_skill(file)
            except (OSError, ValueError, yaml.YAMLError) as error:
                problems.append(f"Skipped the skill in {file}: {reason(error)}")
            else:
                found[skill.name] = skill
    return SkillSearch(skills=list(found.values()), problems=problems)


def read_skill(file: Path) -> Skill:
    """Read a SKILL.md file: a header between two --- lines, then the instructions."""
    parts = SKILL_FILE.match(file.read_text(encoding="utf-8-sig"))
    if parts is None:
        raise ValueError("it needs a header between two --- lines")
    header = yaml.safe_load(parts["header"])
    if not isinstance(header, dict):
        raise ValueError("the header needs a name and a description")
    return Skill.model_validate(
        {**header, "instructions": parts["instructions"].strip(), "folder": file.parent}
    )


def reason(error: Exception) -> str:
    """What is wrong with a skill, in one line."""
    if isinstance(error, ValidationError):
        fields = ", ".join(str(problem["loc"][0]) for problem in error.errors())
        return f"missing or wrong: {fields}"
    return " ".join(str(error).split())


def skill_list(skills: list[Skill]) -> str:
    """The part of the system prompt about skills. Only names and descriptions: that is the point."""
    if not skills:
        return ""
    lines = "\n".join(f"- {skill.name}: {skill.description}" for skill in skills)
    return (
        "\nSkills are instructions for certain kinds of work. When one fits the task, "
        f"open it with open_skill first and follow it.\n{lines}\n"
    )


def open_skill(arguments: OpenSkillArguments) -> ToolResult:
    """The open_skill tool: the full instructions of one skill."""
    skills = {skill.name: skill for skill in find_skills().skills}
    skill = skills.get(arguments.name)
    if skill is None:
        known = ", ".join(skills) or "none"
        return ToolResult(text=f"There is no skill called {arguments.name}. There are: {known}", ok=False)
    return ToolResult(text=f"Files this skill mentions are in {skill.folder}\n\n{skill.instructions}")


open_skill_tool = Tool(
    name="open_skill",
    description="Get the full instructions of one of the skills in your list.",
    arguments=OpenSkillArguments,
    run=open_skill,
    permission=lambda arguments: "allow",
)
