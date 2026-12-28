# Harness Space

A coding agent harness, grown one layer at a time. Each commit adds one idea.

## Setup

```bash
uv venv
uv pip install -r requirements.txt
cp .env.sample .env
```

Put your Gemini key and the model you want in `.env`. You can also put them in `.hspace/.env` in your home folder; a value in the project's own `.env` wins.

## Run

```bash
uv run server/app.py                 # open a chat
uv run server/app.py "say hello"     # do one task and stop
uv run server/app.py --resume        # go on with the last chat in this folder
uv run server/app.py --model NAME    # use another model this time
```

To use it in any other folder, add `bin` to your PATH (Windows) or make an alias (Linux and Mac). Then go to a project and type `hspace`.

```bash
alias hspace='~/harness-space/.venv/bin/python ~/harness-space/server/app.py'
```

In a chat, `/new` starts over, `/chats` opens an earlier chat, `/rewind` goes back to before one of your messages and `/help` lists the commands. Chats are saved in `.hspace/chats` in your home folder. 
Reading files in the project and commands that only list things run without a question. Everything else needs your yes, and a few dangerous commands never run. Answer `a` to allow the same command, or changes to the same file, until you close the program. This is not a wall: read a command before you allow it.

For a bigger job the model writes a plan and ticks off the steps as it works.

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
