import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, create_model

from models.pydantic_models import CustomSettings, CustomTool, Permission, Tool, ToolResult
from services.shell_service import describe_result, run_command
from services.toolbox import describe, explain

FILE = Path(".hspace") / "settings.json"
TYPES = {"string": str, "integer": int, "number": float, "boolean": bool}
STRICTNESS: tuple[Permission, ...] = ("allow", "ask", "block")


def load_custom_settings(trust: bool = False) -> tuple[CustomSettings, str | None]:
    """
    Your own rules and tools, from your home folder and from the project.

    The file of a project comes with whatever you download, and it can allow
    commands and start programs. So it counts only if you trust the project, which only you can
    say: with --trust, or in the file in your home folder.

    Returns the settings, and a note when a file was left out.
    """
    home, project = Path.home() / FILE, Path.cwd() / FILE
    custom = read_file(home) if home.is_file() else CustomSettings()
    if not project.is_file() or project.resolve() == home.resolve():
        return custom, None
    if trust or Path.cwd().resolve() in [folder.expanduser().resolve() for folder in custom.trusted_projects]:
        return merge(custom, read_file(project)), None
    return custom, (
        f"Ignored {project}, because it can allow commands and start programs. Read it, and if you trust it, "
        f"use --trust or add this folder to trusted_projects in {home}."
    )


def read_file(file: Path) -> CustomSettings:
    """Read one file. A mistake stops the program: a rule that is silently ignored would be worse."""
    try:
        return CustomSettings.model_validate_json(file.read_text(encoding="utf-8-sig"))
    except ValidationError as error:
        raise SystemExit(f"{file} is wrong: {explain(error)}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise SystemExit(f"{file} can't be read: {error}") from None


def merge(yours: CustomSettings, project: CustomSettings) -> CustomSettings:
    """Both together. Where they disagree about a command, the stricter one wins."""
    commands = dict(yours.commands)
    for command, permission in project.commands.items():
        commands[command] = max(permission, commands.get(command, "allow"), key=STRICTNESS.index)
    return CustomSettings(
        instructions="\n\n".join(text for text in (yours.instructions, project.instructions) if text),
        commands=commands,
        tools=[*yours.tools, *project.tools],
        servers={**project.servers, **yours.servers},
        trusted_projects=yours.trusted_projects,
    )


def custom_tool(spec: CustomTool) -> Tool:
    """
    A tool that is a command of yours.

    The arguments reach it as JSON on its standard input. They never become a
    part of the command itself, because then the model could write
    "5; delete everything" as a number, and the shell would do it.
    """

    def run(arguments: BaseModel) -> ToolResult:
        given = json.dumps(arguments.model_dump(exclude_none=True))
        return describe_result(run_command(spec.command, given))

    return Tool(
        name=spec.name,
        description=spec.description,
        arguments=arguments_class(spec),
        run=run,
        preview=lambda arguments: f"  runs: {spec.command}\n{describe(arguments)}",
        permission=lambda arguments: spec.permission,
    )


def arguments_class(spec: CustomTool) -> type[BaseModel]:
    """Make the Pydantic class that every other tool has in its code."""
    fields = {}
    for name, argument in spec.arguments.items():
        kind = TYPES[argument.type]
        if argument.required:
            fields[name] = (kind, Field(description=argument.description))
        else:
            fields[name] = (kind | None, Field(default=None, description=argument.description))
    return create_model(f"{spec.name}_arguments", **fields)


def check_names(tools: list[Tool]) -> None:
    """Two tools with one name would hide each other."""
    names = [tool.name for tool in tools]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise SystemExit(f"More than one tool is called {', '.join(twice)}. Rename yours in {FILE}.")
