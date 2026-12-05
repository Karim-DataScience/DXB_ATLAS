"""Complète une SLPK avec les champs d'attributs manquants (le script de téléchargement initial ne récupérait que `f_0`).

    python src/slpk_fetch_attributes.py --list                       # champs disponibles dans la couche
    python src/slpk_fetch_attributes.py --fields height,roofarea     # noms (insensibles à la casse), ou --all
Les tampons sont écrits dans data/raw/slpk_attrs/<nœud>/<clé>.bin.gz (reprise possible, la SLPK n'est pas modifiée : un zip de
plusieurs Go qu'on rouvre en écriture risque d'être corrompu s'il est interrompu).
"""
import argparse
import os
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor

from common import get_logger, http, load_config, path, step
from inspect_slpk import find_slpk
from slpk import node_ids, read_json

log = get_logger("slpk_fetch_attributes")
_local = threading.local()


def session():
    if not hasattr(_local, "s"):
        _local.s = http()
    return _local.s


def tasks_for(zf, keys):
    """(nœud, clé) à récupérer : seulement les attributs que le document du nœud annonce."""
    out = []
    for nid in node_ids(zf):
        node = read_json(zf, f"nodes/{nid}/3dNodeIndexDocument.json") or {}
        for a in node.get("attributeData") or []:
            href = a.get("href", "")
            parts = [p for p in href.split("/") if p and p != "."]
            if len(parts) >= 3 and parts[0] == "attributes" and parts[1] in keys:
                out.append((nid, parts[1]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slpk")
    ap.add_argument("--fields", help="noms de champs séparés par des virgules")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    with step("slpk_fetch_attributes") as rec:
        p = find_slpk(cfg, args.slpk)
        base = cfg["slpk"]["base_url"]
        with zipfile.ZipFile(p) as zf:
            layer = read_json(zf, "3dSceneLayer.json") or {}
            infos = layer.get("attributeStorageInfo") or []
            by_name = {(i.get("name") or "").lower(): i.get("key") for i in infos}
            if args.list or not (args.fields or args.all):
                for i in infos:
                    log.info("champ %s -> clé %s (%s)", i.get("name"), i.get("key"), (i.get("attributeValues") or i.get("objectIds") or {}).get("valueType"))
                rec["metrics"] = {"fields": [i.get("name") for i in infos]}
                return
            if args.all:
                keys = {i.get("key") for i in infos}
            else:
                wanted = [w.strip().lower() for w in args.fields.split(",") if w.strip()]
                missing = [w for w in wanted if w not in by_name]
                if missing:
                    raise RuntimeError(f"Champs inconnus : {missing}. Disponibles : {sorted(by_name)}")
                keys = {by_name[w] for w in wanted}
            todo = tasks_for(zf, keys)
        root = path("data", "raw", "slpk_attrs", "x")
        root = os.path.dirname(root)
        todo = [(n, k) for n, k in todo if not os.path.exists(os.path.join(root, n, k + ".bin.gz"))]
        rec["metrics"] = {"to_fetch": len(todo), "keys": sorted(keys)}
        log.info("%d tampons à récupérer", len(todo))
        failed = []

        def work(t):
            nid, key = t
            try:
                r = session().get(f"{base}/nodes/{nid}/attributes/{key}/0", timeout=60)
                if r.status_code != 200:
                    failed.append(t)
                    return
                os.makedirs(os.path.join(root, nid), exist_ok=True)
                with open(os.path.join(root, nid, key + ".bin.gz"), "wb") as f:
                    f.write(r.content)
            except Exception:  # noqa: BLE001
                failed.append(t)

        with ThreadPoolExecutor(max_workers=12) as ex:
            list(ex.map(work, todo))
        rec["metrics"]["failed"] = len(failed)
        if failed:
            rec["warnings"].append(f"{len(failed)} tampons en échec (relancer : la reprise saute ceux déjà reçus)")


if __name__ == "__main__":
    main()
