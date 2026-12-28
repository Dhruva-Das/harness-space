---
name: new-tool
description: How to add a new tool to this harness
---
A tool is something the model may ask for. To add one:

1. In `server/models/pydantic_models.py`, add a class for its arguments. Give every
   field a `Field(description=...)`, because the model reads those.
2. In `server/services/<name>_service.py`, write a function that takes that class and
   returns a `ToolResult`. When something goes wrong, return `ok=False` with a text that
   tells the model what to do instead.
3. At the end of that file, create the `Tool`. The description says when to use it.
   Every call asks the user first. Give it a `permission` function only when some calls
   can do no harm.
4. Add the tool to the list in `server/app.py`.
5. Add tests in `tests/test_<name>.py`: one for when it works, one for each way it fails.

Run `uv run pytest` before you say it is done.
