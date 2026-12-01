"""Classification des façades par CLIP (zero-shot) à partir des photos Mapillary reliées aux bâtiments.

Cible : bâtiments encore indéterminés + bâtiments ayant un label humain (pour mesurer la qualité). `--all` : tous ceux qui ont une photo.
La qualité est MESURÉE sur labels/human_labels.csv ; les prédictions ne sont écrites dans `class` que si la borne basse
de l'exactitude (IC 95 %) atteint vision.min_audited_accuracy. Sinon elles restent dans la table vision_predictions.
Attention : avec peu de labels (60), les réglages de prompts faits sur ces mêmes labels rendent la mesure optimiste.
"""
import argparse
import csv
import json
import os
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from common import RUN_ID, connect, get_logger, http, load_config, now, path, step, table_exists
from vision_clip import aggregate, class_logits, evaluate, softmax

log = get_logger("11_vision_classify")
_local = threading.local()
UNDETERMINED = ("inconnu", "immeuble_indetermine", "residentiel_indetermine")


def session():
    if not hasattr(_local, "s"):
        _local.s = http()
    return _local.s


def fetch_image(photo_id, url, token, dest):
    """Télécharge la miniature ; si le lien signé a expiré, en redemande un à l'API Mapillary."""
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return True
    try:
        for attempt in (0, 1):
            if attempt == 1:
                if not token or "xxxx" in token:
                    return False
                r = session().get(f"https://graph.mapillary.com/{photo_id.split('/')[-1]}",
                                  params={"access_token": token, "fields": "thumb_1024_url"}, timeout=30)
                url = r.json().get("thumb_1024_url") if r.status_code == 200 else None
            if not url:
                continue
            r = session().get(url, timeout=30)
            if r.status_code == 200 and len(r.content) > 1000:
                with open(dest, "wb") as f:
                    f.write(r.content)
                return True
    except Exception:  # noqa: BLE001  (réseau : on ignore cette photo)
        return False
    return False


def read_labels():
    p = path("labels", "human_labels.csv")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8", newline="") as f:
        return {r["building_id"]: r["human_class"] for r in csv.DictReader(f) if r.get("human_class")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="tous les bâtiments ayant une photo")
    ap.add_argument("--limit", type=int, help="limiter le nombre de bâtiments (test rapide)")
    args = ap.parse_args()
    cfg = load_config()
    v = cfg["vision"]
    with step("11_vision_classify") as rec:
        try:
            import torch
            from PIL import Image
            from transformers import CLIPModel, CLIPProcessor
        except ImportError:
            rec["warnings"].append("torch/transformers/pillow absents : étape ignorée (.\\run.ps1 vision)")
            return
        con = connect(cfg)
        for t in ("buildings", "photo_building", "photos"):
            if not table_exists(con, t):
                raise RuntimeError(f"Table {t} absente : lance le pipeline (étapes 03 à 05)")
        labels = read_labels()
        con.execute("CREATE OR REPLACE TEMP TABLE vision_targets (id VARCHAR)")
        if args.all:
            con.execute("INSERT INTO vision_targets SELECT id FROM buildings")
        else:
            ph = ",".join("?" * len(UNDETERMINED))
            con.execute(f"INSERT INTO vision_targets SELECT id FROM buildings WHERE class IN ({ph})", list(UNDETERMINED))
            if labels:
                con.executemany("INSERT INTO vision_targets VALUES (?)", [(i,) for i in labels])
        rows = con.execute("""
            WITH ranked AS (
              SELECT pb.building_id, p.id AS photo_id, p.url,
                     row_number() OVER (PARTITION BY pb.building_id ORDER BY pb.dist_m) AS rk
              FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
              WHERE p.source = 'mapillary' AND NOT coalesce(p.is_pano, false)
                AND pb.dist_m BETWEEN ? AND ? AND pb.building_id IN (SELECT id FROM vision_targets))
            SELECT building_id, photo_id, url FROM ranked WHERE rk <= ?""",
                           [v["min_dist_m"], v["max_dist_m"], v["photos_per_building"]]).fetchall()
        if args.limit:
            keep = set(sorted({r[0] for r in rows})[: args.limit])
            rows = [r for r in rows if r[0] in keep]
        if not rows:
            rec["warnings"].append("Aucune photo exploitable pour les bâtiments ciblés")
            return
        rec["metrics"]["buildings_targeted"] = len({r[0] for r in rows})
        rec["metrics"]["photos_selected"] = len(rows)

        # ---- téléchargement (cache disque)
        token = os.environ.get("MAPILLARY_TOKEN", "")
        dests = {r[1]: path("data", "media", "mapillary", r[1].split("/")[-1] + ".jpg") for r in rows}
        with ThreadPoolExecutor(max_workers=v["download_workers"]) as ex:
            okflags = list(ex.map(lambda r: fetch_image(r[1], r[2], token, dests[r[1]]), rows))
        rows = [r for r, ok in zip(rows, okflags) if ok]
        rec["metrics"]["photos_downloaded"] = len(rows)
        if not rows:
            raise RuntimeError("Aucune image téléchargeable (liens expirés ? relancer 04_harvest_media.py --refresh)")

        # ---- modèle
        names = list(v["prompts"])
        flat = [p for c in names for p in v["prompts"][c]]
        owner = [j for j, c in enumerate(names) for _ in v["prompts"][c]]
        device = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if device == "cuda" else torch.float32
        proc = CLIPProcessor.from_pretrained(v["model"])
        model = CLIPModel.from_pretrained(v["model"], torch_dtype=dtype).eval()
        try:
            model = model.to(device)
        except Exception as ex:  # noqa: BLE001  (ex. GPU trop récent pour la version de torch)
            rec["warnings"].append(f"GPU inutilisable ({type(ex).__name__}) : calcul sur CPU, plus lent")
            device, dtype = "cpu", torch.float32
            model = model.float().to("cpu")
        rec["metrics"]["device"] = device
        log.info("modèle %s sur %s, %d photos", v["model"], device, len(rows))

        per_building = defaultdict(list)
        bs = v["batch_size"]
        with torch.no_grad():
            for i in range(0, len(rows), bs):
                batch, imgs, owners_b = rows[i:i + bs], [], []
                for r in batch:
                    try:
                        imgs.append(Image.open(dests[r[1]]).convert("RGB"))
                        owners_b.append(r[0])
                    except Exception:  # noqa: BLE001  (image corrompue)
                        continue
                if not imgs:
                    continue
                inp = proc(text=flat, images=imgs, return_tensors="pt", padding=True).to(device)
                inp["pixel_values"] = inp["pixel_values"].to(dtype)
                logits = model(**inp).logits_per_image.float().cpu().numpy()
                probs = softmax(class_logits(logits, owner, len(names)))
                for b, p in zip(owners_b, probs):
                    per_building[b].append(p)

        pred = {}
        for b, plist in per_building.items():
            cls, proba, P = aggregate(plist, names)
            pred[b] = (cls, proba, len(plist), P)
        con.execute("""CREATE OR REPLACE TABLE vision_predictions (run_id VARCHAR, building_id VARCHAR, pred_class VARCHAR,
                       proba DOUBLE, n_photos INTEGER, model VARCHAR, probs VARCHAR)""")
        con.executemany("INSERT INTO vision_predictions VALUES (?,?,?,?,?,?,?)", [
            (RUN_ID, b, c, p, n, v["model"], json.dumps({k: round(float(x), 3) for k, x in zip(names, P)}))
            for b, (c, p, n, P) in pred.items()])
        rec["metrics"]["buildings_predicted"] = len(pred)

        # ---- évaluation sur les labels humains + porte d'application
        metrics = evaluate({b: (c, p) for b, (c, p, _, _) in pred.items()}, labels, accept=v["accept_proba"])
        metrics.update({"run_id": RUN_ID, "ts": now(), "model": v["model"]})
        with open(path("reports", "vision_metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2, ensure_ascii=False)
        rec["metrics"]["eval"] = {k: metrics.get(k) for k in ("n", "accuracy", "accuracy_ci95", "accuracy_when_confident")}
        gate_ok, why = not v.get("apply_requires_audit", True), ""
        if not gate_ok:
            pass
        elif metrics.get("n", 0) == 0:
            why = "aucun label humain pour mesurer la qualité (lance audit_score.py)"
        else:
            lo, need = metrics["accuracy_ci95"][0], v["min_audited_accuracy"]
            gate_ok = lo >= need
            why = f"borne basse de l'exactitude mesurée = {lo:.2f} < {need:.2f} exigé (n={metrics['n']})"
        rec["metrics"]["applied_to_buildings"] = bool(gate_ok)
        if gate_ok:
            ph = ",".join("?" * len(UNDETERMINED))
            con.execute(f"""UPDATE buildings SET class = p.pred_class, class_method = 'vision_clip',
                                   confidence = round(p.proba * 0.6, 3)
                            FROM vision_predictions p
                            WHERE buildings.id = p.building_id AND p.proba >= ? AND buildings.class IN ({ph})
                              AND buildings.class_method IS DISTINCT FROM 'human'""", [v["accept_proba"], *UNDETERMINED])
        else:
            rec["warnings"].append(f"Prédictions vision NON appliquées ({why}). Table vision_predictions disponible.")
        con.close()


if __name__ == "__main__":
    main()
