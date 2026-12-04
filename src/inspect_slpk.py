"""Inspecte la SLPK DEWA téléchargée (structure, champs d'attributs, exemples) -> reports/slpk_inspect.json.

    python src/inspect_slpk.py [chemin\\vers\\Dubai_3D.slpk]
Le rapport est petit : envoie-le pour qu'on décide comment extraire hauteurs et emprises.
"""
import argparse
import json
import os
import zipfile
from pathlib import Path

from common import get_logger, load_config, path, step
from slpk import inspect_archive

log = get_logger("inspect_slpk")


def find_slpk(cfg, given=None):
    cands = [given] if given else []
    cands += [cfg.get("slpk", {}).get("path"), "Dubai_3D.slpk", "D:/plan/Dubai_3D.slpk", path("data", "raw", "slpk", "Dubai_3D.slpk"),
              str(Path.home() / "Downloads" / "Dubai_3D.slpk")]
    for c in cands:
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError("Dubai_3D.slpk introuvable : passe son chemin en argument (python src\\inspect_slpk.py <chemin>)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slpk", nargs="?")
    args = ap.parse_args()
    cfg = load_config()
    with step("inspect_slpk") as rec:
        p = find_slpk(cfg, args.slpk)
        log.info("archive : %s (%.1f Mo)", p, os.path.getsize(p) / 1e6)
        with zipfile.ZipFile(p) as zf:
            rep = inspect_archive(zf)
        rep["archive"] = str(p)
        rep["archive_bytes"] = os.path.getsize(p)
        out = path("reports", "slpk_inspect.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False, default=str)
        rec["metrics"] = {"nodes": rep["nodes"], "attribute_fields": [a["name"] for a in rep["attribute_fields"]],
                          "layerType": rep["layer"].get("layerType"), "file": out}


if __name__ == "__main__":
    main()
