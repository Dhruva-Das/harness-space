# Harness Space

A coding agent harness, grown one layer at a time. Each commit adds one idea.

## Setup

```bash
uv venv --python 3.12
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

In a chat, `/new` starts over, `/chats` opens an earlier chat, `/rewind` goes back to before one of your messages and `/help` lists the commands. Ctrl-J starts a new line and the up arrow brings back earlier messages. When a chat gets long, the older messages are replaced by a summary; `/compact` does it right away. Chats are saved in `.hspace/chats` in your home folder. 
Reading files in the project and commands that only list things run without a question. Everything else needs your yes, and a few dangerous commands never run. Answer `a` to allow the same command, or changes to the same file, until you close the program. This is not a wall: read a command before you allow it.

If you have [Codex](https://github.com/openai/codex), commands also run in its open source sandbox. They can write only in the project and in the folder for temporary files, and they have no internet. It works with the Codex CLI and with the copy inside the ChatGPT app or VS Code extension, and it needs no account. On Linux, install `bubblewrap` too. The first lines of a chat say whether it is on. `SANDBOX=false` in `.env` turns it off, for example to install packages.

For a bigger job the model writes a plan and ticks off the steps as it works. To find out how something works, it can send an explorer: a second agent that can only read and search, and whose findings come back as a short report.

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
