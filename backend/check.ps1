# Runs every backend check: format, lint, tests. Usage (from backend/): .\check.ps1
$ErrorActionPreference = "Stop"
$py = "$env:USERPROFILE\miniconda3\envs\trip-planner\python.exe"
if ($env:CONDA_PREFIX) { $py = "python" }

& $py -m ruff format --check .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $py -m ruff check .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $py -m pytest -q -p no:cacheprovider @args
exit $LASTEXITCODE
