# Windows convenience runner. Usage:
#   .\run_tests.ps1          unit tests + DeepEval suites (needs a judge key in .env)
#   .\run_tests.ps1 unit     offline unit tests only
param([string]$Mode = "all")
Set-Location $PSScriptRoot
$py = ".\venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
if ($Mode -eq "unit") { & $py -m pytest backend/tests/test_unit.py -q }
else { & $py -m pytest backend/tests/test_unit.py tests -v -s }
exit $LASTEXITCODE
