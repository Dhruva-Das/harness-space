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
uv run server/app.py "say hello"
```

## Test

```bash
uv run pytest
```

The tests use a fake provider, so they need no key and no internet.
