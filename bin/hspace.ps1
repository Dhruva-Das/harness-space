# Starts the agent in the folder you are in. It always uses its own Python,
# so it does not matter which project or virtual environment is active.
$root = Split-Path $PSScriptRoot
& "$root\.venv\Scripts\python.exe" "$root\server\app.py" @args
exit $LASTEXITCODE
