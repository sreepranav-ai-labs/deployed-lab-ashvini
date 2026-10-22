# One command to test, run and score the lab (Windows PowerShell).
#   .\scripts\check.ps1                                  # tests + keyword baseline on golden + baseline gate
#   .\scripts\check.ps1 -Split dev -Gate local_model -Limit 10   # with a local model (set LAB_PROVIDER/LAB_MODEL first)
param(
    [string]$Split = "golden",
    [string]$Gate = "baseline",
    [int]$Limit = 0
)
$ErrorActionPreference = "Stop"
$out = "runs/$Gate-$Split"
Write-Host "== 1/3 Unit tests" -ForegroundColor Cyan
pytest -q
if ($LASTEXITCODE -ne 0) { Write-Host "Tests failed. Stop here and share the output." -ForegroundColor Red; exit 1 }
Write-Host "== 2/3 Run ($Split, provider: $($env:LAB_PROVIDER))" -ForegroundColor Cyan
python -m ashvini_lab.phase1.run --split $Split --out $out --limit $Limit
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "== 3/3 Score against the '$Gate' gate" -ForegroundColor Cyan
python evals/run_eval.py --run $out --split $Split --gate $Gate
exit $LASTEXITCODE
