"""Étape 6 : manifeste de traçabilité (lineage) : quelles données, quelles versions, quel code ont produit la base."""
import hashlib
import json
import os
import platform
from importlib import metadata

from common import RUN_ID, VERSION, connect, git_commit, load_config, now, path, step, table_exists


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_files(raw_dir):
    """Fichiers (et seulement eux : data/raw contient aussi des dossiers, ex. gba/) avec taille et empreinte."""
    return {fn: {"bytes": os.path.getsize(os.path.join(raw_dir, fn)), "sha256": sha256(os.path.join(raw_dir, fn))}
            for fn in sorted(os.listdir(raw_dir))
            if not fn.endswith(".state") and os.path.isfile(os.path.join(raw_dir, fn))}


def tree_sizes(root):
    """Taille de chaque fichier d'un dossier volumineux (sans empreinte : plusieurs Go)."""
    if not os.path.isdir(root):
        return {}
    return {os.path.relpath(os.path.join(r, f), root).replace("\\", "/"): os.path.getsize(os.path.join(r, f))
            for r, _, fs in os.walk(root) for f in fs}


def pkg(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def main():
    cfg = load_config()
    with step("07_manifest") as rec:
        raw = path("data", "raw", "x")
        raw_dir = os.path.dirname(raw)
        files = raw_files(raw_dir)
        con = connect(cfg)
        tables = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                  for t in ["buildings", "roads", "roads_osm", "trees", "photos", "landmarks",
                            "photo_building", "landmark_building", "ml_predictions"] if table_exists(con, t)}
        con.close()
        manifest = {"run_id": RUN_ID, "generated": now(), "code_version": VERSION, "git_commit": git_commit(),
                    "area": cfg["area"], "bbox": cfg["areas"][cfg["area"]], "crs_metric": cfg["crs_metric"],
                    "python": platform.python_version(),
                    "packages": {p: pkg(p) for p in ["duckdb", "overturemaps", "requests", "pyyaml"]},
                    "raw_files": files, "gba_files_bytes": tree_sizes(os.path.join(raw_dir, "gba")), "tables": tables,
                    "sources_licences": "voir DATA_LICENSES.md"}
        with open(path("data", "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        rec["metrics"] = {"raw_files": len(files), "tables": len(tables)}


if __name__ == "__main__":
    main()
