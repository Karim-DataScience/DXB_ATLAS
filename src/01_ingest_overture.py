"""Étape 1a : bâtiments + routes Overture Maps pour la zone active (idempotent : --force pour retélécharger)."""
import argparse
import importlib.util
import os
import subprocess
import sys

from common import bbox, load_config, path, step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    b = bbox(cfg)
    bb = f"{b['west']},{b['south']},{b['east']},{b['north']}"
    with step("01_ingest_overture") as rec:
        # Appel par `python -m overturemaps` et non par overturemaps.exe : le lanceur .exe d'un venv déplacé garde l'ancien chemin et échoue
        # (« Fatal error in launcher », vu le 9 décembre : venv copié depuis Downloads\dubai-atlas).
        if importlib.util.find_spec("overturemaps") is None:
            raise RuntimeError("Module 'overturemaps' introuvable : active le venv (.\\.venv\\Scripts\\Activate.ps1) "
                               "et fais `pip install -r requirements.txt`.")
        exe = [sys.executable, "-m", "overturemaps"]
        for typ in ["building", "segment"]:
            out = path("data", "raw", f"overture_{typ}_{cfg['area']}.parquet")
            if os.path.exists(out) and not args.force:
                rec["metrics"][f"{typ}_cached"] = True
                continue
            res = subprocess.run([*exe, "download", f"--bbox={bb}", "-f", "geoparquet", f"--type={typ}", "-o", out],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"overturemaps a échoué ({typ}) : {res.stderr[-400:]}")
            rec["metrics"][f"{typ}_bytes"] = os.path.getsize(out)
        for typ in ["water", "building_part", "land_use", "land"]:                   # couches de décor : une panne (réseau, type inconnu de la CLI) n'arrête pas le pipeline
            out = path("data", "raw", f"overture_{typ}_{cfg['area']}.parquet")
            if os.path.exists(out) and not args.force:
                rec["metrics"][f"{typ}_cached"] = True
                continue
            res = subprocess.run([*exe, "download", f"--bbox={bb}", "-f", "geoparquet", f"--type={typ}", "-o", out], capture_output=True, text=True)
            if res.returncode != 0:
                detail = (res.stderr.strip() or res.stdout.strip() or "aucun message")[-200:]
                rec["warnings"].append(f"overturemaps : couche {typ} non téléchargée (code {res.returncode} : {detail}) : scène sans {typ}")
            else:
                rec["metrics"][f"{typ}_bytes"] = os.path.getsize(out)


if __name__ == "__main__":
    main()
