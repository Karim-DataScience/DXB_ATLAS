# Raccourcis PowerShell :  .\run.ps1 setup | ml | vision | heights | export | fiches | pack | gpu | test | run | status | pilot
param([Parameter(Position=0)][string]$cmd = "run", [Parameter(ValueFromRemainingArguments = $true)]$rest)
switch ($cmd) {
  "setup"  { if (-not (Test-Path .venv)) { python -m venv .venv }; .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
             if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Edite .env (token Mapillary)" } }
  "vision" { .\.venv\Scripts\python.exe -m pip install -r requirements-vision.txt; .\.venv\Scripts\python.exe -m pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu128 }
  "heights" { .\.venv\Scripts\python.exe -m pip install -r requirements-heights.txt }
  "pack"   { $name = Split-Path -Leaf (Get-Location); $zip = "${name}_COMPLET_$(Get-Date -Format dd_MM).zip"
             Push-Location ..
             tar -a -c -f $zip --exclude .venv --exclude data --exclude logs --exclude reports --exclude mlruns --exclude models --exclude .git --exclude __pycache__ --exclude .ruff_cache --exclude .pytest_cache --exclude .env --exclude "*.duckdb" --exclude "*.parquet" --exclude "*.npz" --exclude "*.log" $name
             Pop-Location; Write-Host "Archive : $((Resolve-Path ..).Path)\$zip" }
  "comfy" { .\.venv\Scripts\python.exe src\comfy_textures.py @rest }
  "photos" { .\.venv\Scripts\python.exe src\photo_textures.py @rest }
  "fiches" { .\.venv\Scripts\python.exe src\fiches.py @rest }
  "export" { .\.venv\Scripts\python.exe src\14_export_3d.py @rest }
  "gpu"    { .\.venv\Scripts\python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'pas de GPU')" }
  "ml"     { .\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt }
  "test"   { .\.venv\Scripts\python.exe -m ruff check .; .\.venv\Scripts\python.exe -m pytest -q }
  "run"    { .\.venv\Scripts\python.exe src\run_pipeline.py }
  "statut" { .\.venv\Scripts\python.exe src\run_pipeline.py --status }
  "status" { .\.venv\Scripts\python.exe src\run_pipeline.py --status }
  "pilot"  { .\.venv\Scripts\python.exe src\run_pipeline.py --area pilot_downtown }
  default  { Write-Host "Commandes : setup | ml | test | run | status | pilot" }
}
