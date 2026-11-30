"""Étape 1a : télécharge bâtiments + routes Overture Maps (dernière release) pour la zone active."""
import subprocess
import sys
from common import load_config, bbox, path

cfg = load_config()
b = bbox(cfg)
bb = f"{b['west']},{b['south']},{b['east']},{b['north']}"

for typ in ["building", "segment"]:          # segment = routes (theme transportation)
    out = path("data", "raw", f"overture_{typ}_{cfg['area']}.parquet")
    cmd = ["overturemaps", "download", f"--bbox={bb}", "-f", "geoparquet",
           f"--type={typ}", "-o", out]
    print(">>", " ".join(cmd))
    if subprocess.run(cmd).returncode != 0:
        sys.exit(f"Échec du téléchargement Overture ({typ}). Vérifie `pip install overturemaps`.")
print("OK")
