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

## Test

```bash
uv run pytest
```

The tests use a fake provider, so they need no key and no internet.
