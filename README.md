# Harness Space

A coding agent for your terminal, built from scratch in small steps to see how one works. Each commit adds one idea, so the history reads like a tutorial.

A language model can only write text. The program around it, the harness, turns that text into work: it runs the commands the model asks for, shows it the results, remembers the conversation and keeps everything within limits.

```
you > the tests fail, can you fix that?

shell
  command: pytest
allow it? y yes, a always, enter no > y
```

## Setup

You need [uv](https://docs.astral.sh/uv/) and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
cp .env.sample .env
```

Put your key and the model you want in `.env`. Any provider that understands the OpenAI format works too: set `MODEL_BASE_URL` to its address.

## Use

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

**From a script.** `--json` prints a report with the answer, every tool call and the tokens used, and the exit code is 1 if the task failed. Nobody is there to answer, so whatever needs a yes is refused, unless you add `--yes`. A `-` stands for text that is piped in.

```bash
hspace --json "which python version does this project need?"
git diff | hspace "review this change:" -
hspace --yes "fix the failing test"     # only where nothing can get lost
```

| In a chat | |
|---|---|
| `/new` | start a new chat |
| `/chats` | open an earlier chat from this folder |
| `/rewind` | go back to before one of your messages; files stay as they are |
| `/compact` | replace the older messages with a summary; long chats do it by themselves |
| `/help`, `/exit` | list the commands, leave |
| Ctrl-J | start a new line |
| Up arrow | bring back an earlier message |
| Ctrl-C | stop what the agent is doing |

## What it may do

| | |
|---|---|
| Runs without a question | reading and searching in the project, commands that only list things |
| Needs your yes | changing files, reading files outside the project, every other command |
| Never runs | a few commands that destroy things, such as `git clean` or `shutdown` |

Answer `a` to allow the same command, or changes to the same file, until you close the program. This is not a wall: read a command before you allow it. `.env` files are never read or changed by the file tools, but a command you allow can still open them.

**Sandbox.** If you have [Codex](https://github.com/openai/codex), commands also run in its open source sandbox. They can write only in the project and in the folder for temporary files, and they have no internet. It works with the Codex CLI and with the copy inside the ChatGPT app or VS Code extension, and it needs no account. On Linux, install `bubblewrap` too. The first lines of a chat say whether it is on. `SANDBOX=false` in `.env` turns it off, for example to install packages.

**What leaves your computer.** Your messages, the files the model reads and the output of commands go to the model provider. Chats are saved as plain text in `.hspace/chats` in your home folder.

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

## Your own rules and tools

Put them in `.hspace/settings.json` in your home folder. All parts are optional.

```json
{
  "instructions": "Prefer the standard library.",
  "commands": {"npm test": "allow", "git push": "block"},
  "tools": [{
    "name": "ticket",
    "description": "Look up a ticket by its number.",
    "command": "python scripts/ticket.py",
    "arguments": {"number": {"type": "integer", "description": "The number after the #"}}
  }]
}
```

- **`instructions`** are added to what the model is told.
- **`commands`** decides about commands that start with these words: `allow`, `ask` or `block`. The strictest rule that fits wins. An allowed command still asks when something the harness can't judge is on the same line, such as `>`, `$` or a second command.
- **`servers`** are explained below.
- **`tools`** are commands of yours. The arguments arrive as JSON on standard input, and what the command prints is the result. A type is `string`, `integer`, `number` or `boolean`, and `"required": false` makes an argument optional. Each call needs your yes, unless the tool has `"permission": "allow"`.

A project can have its own `.hspace/settings.json`. It is ignored until you trust the project, because it comes with whatever you download and can allow commands and start programs. Read it first. Then use `--trust` for one run, or add the folder to `"trusted_projects": ["C:/code/shop"]` in the file in your home folder.

### MCP servers

Many programs offer tools through the [Model Context Protocol](https://modelcontextprotocol.io). Add them to the same file:

```json
{
  "servers": {
    "files": {"command": "npx", "args": ["-y", "some-mcp-server"], "env": {"TOKEN": "$MY_TOKEN"}},
    "issues": {"url": "https://example.com/mcp", "headers": {"Authorization": "Bearer $MY_TOKEN"}, "allow": ["search"]}
  }
}
```

A name starts with a letter. The tools are called `files__read` and so on. Each call needs your yes, except for the tools in `allow`. `$MY_TOKEN` is filled in from your environment. A server that can't be reached is skipped, and what it prints is in `.hspace/logs` in your home folder. Servers run outside the sandbox and with your rights, so add only those you trust. Signing in through a browser isn't supported.

## Settings

These go in `.env`, or in `.hspace/.env` in your home folder. Only the first two are needed.

| Name | Default | |
|---|---|---|
| `GEMINI_API_KEY` | | your key |
| `MODEL_NAME` | | the model that answers |
| `MODEL_BASE_URL` | Gemini | address of the provider |
| `COMMAND_TIMEOUT` | 60 | seconds a command may take |
| `SANDBOX` | true | run commands in the sandbox, if there is one |
| `CODEX_PATH` | | where Codex is, if it isn't found |
| `MAX_ROUNDS` | 30 | model requests for one task |
| `EXPLORE_ROUNDS` | 15 | model requests for one question to the explorer |
| `MAX_CONTEXT` | 100000 | tokens in a request before older messages become a summary |
| `MAX_RESULT_LENGTH` | 20000 | characters of one tool result the model gets |

## How it works

Everything turns around one loop in `agent_service.py`: ask the model, run the tools it wants, add the results to the conversation, ask again. It ends when the model wants no more tools.

| In `server/services` | |
|---|---|
| `agent_service.py` | the loop |
| `model_service.py` | the only place that talks to the provider |
| `toolbox.py` | finds a tool, checks the arguments, asks you, runs it |
| `chat_service.py`, `history_service.py` | the chat and its commands, and the saved conversation |
| `file_service.py`, `write_service.py`, `search_service.py`, `shell_service.py` | the tools |
| `permission_service.py`, `sandbox_service.py` | what may run, and what it can reach |
| `live_service.py` | the time, git and other facts, fresh with every request |
| `seen_service.py` | notices files that changed after the model read them |
| `plan_service.py` | the plan for bigger jobs, repeated so it doesn't get lost |
| `skill_service.py` | instructions that are opened when they are needed |
| `custom_service.py` | your own rules and tools from the settings files |
| `server_service.py` | tools from MCP servers |
| `report_service.py` | the report for `--json` |
| `explore_service.py` | a second agent that looks things up and returns a report |
| `compact_service.py` | turns the older part of a long chat into a summary |

`models/pydantic_models.py` has the shape of all data, `prompts/` what the model is told, and `utils/screen.py` everything you see. With `--json`, `utils/record_screen.py` takes its place.

## Test

```bash
uv run pytest
```

The tests use a fake provider, so they need no key and no internet.
