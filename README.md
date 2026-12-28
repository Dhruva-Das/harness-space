# Harness Space

A coding agent harness, grown one layer at a time. Each commit adds one idea.

## Setup

```bash
uv venv
uv pip install -r requirements.txt
cp .env.sample .env
```

Put your Gemini key and the model you want in `.env`.

## Run

```bash
uv run server/app.py                 # open a chat
uv run server/app.py "say hello"     # do one task and stop
```

In a chat, `/new` starts over and `/help` lists the commands. Nothing runs on your computer before you say yes to it.

## Skills

A skill is a file with instructions for one kind of work, such as how you write commit messages. Put it in `.hspace/skills/<name>/SKILL.md`, in a project or in your home folder:

```
---
name: commit-message
description: How to write a commit message for this project
---
Start with a verb. Explain why, not what.
```

The model always sees the name and the description. It opens the rest only when the task calls for it.

## Test

```bash
uv run pytest
```

The tests use a fake provider, so they need no key and no internet.
