# Runs Python (trip-planner env) with a hard time limit, logging to a file, and never leaves
# orphan processes behind.
# Usage (from backend/):
#   .\scripts\run_with_limit.ps1 -Seconds 600 -Log eval.log -PyArgs "-m scripts.run_eval --limit 3"
param(
    [int]$Seconds = 600,
    [string]$Log = "$env:TEMP\tp_run.log",
    [Parameter(Mandatory = $true)][string]$PyArgs
)
$py = "$env:USERPROFILE\miniconda3\envs\trip-planner\python.exe"
$env:PYTHONUNBUFFERED = "1"
$p = Start-Process -FilePath $py -ArgumentList $PyArgs -RedirectStandardOutput $Log `
    -RedirectStandardError "$Log.err" -NoNewWindow -PassThru
if (-not $p.WaitForExit($Seconds * 1000)) {
    Stop-Process -Id $p.Id -Force
    "TIMED OUT after $Seconds s"
}
"exit code: $($p.ExitCode)"
