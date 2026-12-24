"""Télécharge les bâtiments et routes Overture de la couronne autour d'une zone (une fois ; --force pour recommencer).

    python src\\fetch_context.py --area downtown_bay
"""
import argparse
import os
import subprocess
import sys

import context
from common import bbox, load_config, path, step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--area")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.area:
        os.environ["ATLAS_AREA"] = a.area
    cfg = load_config()
    margin = float(cfg.get("export", {}).get("context_margin_m", 2500.0))
    b = context.expand_bbox(bbox(cfg), margin)
    bb = f"{b['west']},{b['south']},{b['east']},{b['north']}"
    with step("fetch_context") as rec:
        for typ, out in zip(("building", "segment"), context.files(path, cfg["area"])):
            if os.path.exists(out) and not a.force:
                rec["metrics"][f"{typ}_cached"] = True
                continue
            res = subprocess.run([sys.executable, "-m", "overturemaps", "download", f"--bbox={bb}", "-f", "geoparquet", f"--type={typ}", "-o", out],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(f"overturemaps a échoué ({typ}) : {res.stderr[-400:]}")
            rec["metrics"][f"{typ}_bytes"] = os.path.getsize(out)


if __name__ == "__main__":
    main()
