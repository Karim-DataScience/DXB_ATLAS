"""Télécharge GlobalBuildingAtlas pour la tuile de Dubaï et produit les LoD1 GeoJSON avec le script OFFICIEL produce_lod1.py.

    python src/fetch_gba.py --dry-run      # liste les fichiers (et leur taille) sans rien télécharger
    python src/fetch_gba.py                # télécharge (plusieurs Go) puis lance produce_lod1.py

Pourquoi le script officiel : la clé de jointure entre emprises et hauteurs est un détail du format ; le laisser faire la fusion
évite de la deviner. Sorties : data/raw/gba/LoD1_GeoJSON/*.geojson, lues ensuite par 12_ingest_heights.py.
Sources : zhu-xlab/GBA.LoD1 (CC BY-NC 4.0) et zhu-xlab/GBA.ODbLPolygon (ODbL) sur Hugging Face.
"""
import argparse
import os
import shutil
import subprocess
import sys

from common import ROOT, get_logger, load_config, path, step

REPO_LOD1 = "zhu-xlab/GBA.LoD1"
REPO_ODBL = "zhu-xlab/GBA.ODbLPolygon"
log = get_logger("fetch_gba")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-merge", action="store_true", help="télécharger sans lancer produce_lod1.py")
    args = ap.parse_args()
    cfg = load_config()
    h = cfg["heights"]
    base = os.path.join(ROOT, *h["gba_dir"].split("/"))
    with step("fetch_gba") as rec:
        try:
            from huggingface_hub import HfApi, hf_hub_download
        except ImportError:
            raise RuntimeError("huggingface_hub absent : .\\run.ps1 vision (ou pip install huggingface_hub)")
        api = HfApi()
        wanted = []                                        # (repo, fichier du dépôt, dossier local)
        for repo, prefixes in ((REPO_LOD1, ("Polygon", "LoD1")), (REPO_ODBL, ("",))):
            for f in api.list_repo_files(repo, repo_type="dataset"):
                if h["tile"] in f:
                    top = f.split("/")[0] if f.split("/")[0] in ("Polygon", "LoD1") else None
                    local = (top + "/" + "/".join(f.split("/")[1:])) if top else "ODbLPolygon/" + f.replace("ODbLPolygon/", "", 1)
                    wanted.append((repo, f, local))
        if not wanted:
            raise RuntimeError(f"Aucun fichier pour la tuile {h['tile']} : vérifier heights.tile dans config.yaml "
                               "(nom de tuile : ouest_nord_est_sud, ex. e055_n30_e060_n25)")
        total = 0
        for repo, f, local in wanted:
            try:
                size = api.get_paths_info(repo, [f], repo_type="dataset")[0].size or 0
            except Exception:  # noqa: BLE001
                size = 0
            total += size
            log.info("%s : %s -> %s (%.0f Mo)", repo, f, local, size / 1e6)
        rec["metrics"] = {"files": len(wanted), "total_gb": round(total / 1e9, 2)}
        if args.dry_run:
            return
        for repo, f, local in wanted:
            dest = os.path.join(base, *local.split("/"))
            if os.path.exists(dest):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = hf_hub_download(repo, f, repo_type="dataset")
            shutil.copyfile(src, dest)
        script = os.path.join(base, "produce_lod1.py")
        if not os.path.exists(script):
            shutil.copyfile(hf_hub_download(REPO_LOD1, "produce_lod1.py", repo_type="dataset"), script)
        if args.skip_merge:
            return
        try:
            import fiona  # noqa: F401
        except ImportError:
            raise RuntimeError("produce_lod1.py a besoin de `fiona` : lance `.\\run.ps1 heights` (ou pip install fiona), puis relance "
                               "cette commande (les fichiers déjà téléchargés sont conservés)")
        log.info("fusion des emprises et des hauteurs avec produce_lod1.py")
        # le script officiel imprime des emoji : sans UTF-8 forcé, la console Windows (cp1252) le fait planter
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        res = subprocess.run([sys.executable, "produce_lod1.py"], cwd=base, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", env=env)
        if res.returncode != 0:
            raise RuntimeError("produce_lod1.py a échoué : " + (res.stderr or res.stdout)[-800:] +
                               "\n(essaie `python produce_lod1.py --help` dans " + base + ")")
        out = path(*h["gba_dir"].split("/"), "LoD1_GeoJSON", "x")
        rec["metrics"]["lod1_geojson"] = os.listdir(os.path.dirname(out))


if __name__ == "__main__":
    main()
