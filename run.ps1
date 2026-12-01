# Raccourcis PowerShell :  .\run.ps1 setup | ml | test | run | status | pilot
param([Parameter(Position=0)][string]$cmd = "run")
switch ($cmd) {
  "setup"  { if (-not (Test-Path .venv)) { python -m venv .venv }; .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
             if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Edite .env (token Mapillary)" } }
  "ml"     { .\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt }
  "test"   { .\.venv\Scripts\python.exe -m ruff check .; .\.venv\Scripts\python.exe -m pytest -q }
  "run"    { .\.venv\Scripts\python.exe src\run_pipeline.py }
  "status" { .\.venv\Scripts\python.exe src\run_pipeline.py --status }
  "pilot"  { .\.venv\Scripts\python.exe src\run_pipeline.py --area pilot_downtown }
  default  { Write-Host "Commandes : setup | ml | test | run | status | pilot" }
}
