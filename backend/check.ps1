# Runs every backend check: format, lint, tests. Usage (from backend/): .\check.ps1
$ErrorActionPreference = "Stop"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) { $py = "python" }

& $py -m ruff format --check .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $py -m ruff check .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $py -m pytest -q -p no:cacheprovider @args
exit $LASTEXITCODE
