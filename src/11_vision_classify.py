"""Classification des façades par CLIP à partir des photos Mapillary reliées aux bâtiments.

Quatre méthodes, comparées sur tes labels humains (labels/human_labels.csv) :
  - zero_shot     : texte seul (prompts de config.yaml), moyenne simple des photos ;
  - zero_shot_vis : idem, mais les photos où le bâtiment n'est pas visible (classe vision.not_visible_class) comptent moins ;
  - probe         : régression logistique sur les embeddings d'images (pondérés par la visibilité), entraînée sur tes labels ;
  - stack         : empile la sonde, le zero-shot et la géométrie du bâtiment (aire, compacité, voisinage).
La meilleure (borne basse de l'IC 95 %) est retenue ; ses prédictions ne sont écrites dans `class` que si cette borne atteint
vision.min_audited_accuracy. Sinon elles restent dans vision_predictions. Les embeddings sont mis en cache (data/media/emb_*.npz).
Attention : choisir la méthode et les réglages sur les mêmes labels rend la mesure optimiste ; un échantillon neuf la corrige.
"""
import argparse
import csv
import json
import os
import re
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from common import RUN_ID, connect, get_logger, http, load_config, now, path, step, table_exists
from ml_classify import load_geometry
from vision_clip import (aggregate, aggregate_visible, class_logits, evaluate, mean_embedding, photo_weights, probe_cv,
                         probe_fit_predict, softmax, stack_cv, stack_fit_predict, weighted_mean_embedding)

log = get_logger("11_vision_classify")
_local = threading.local()
UNDETERMINED = ("inconnu", "immeuble_indetermine", "residentiel_indetermine")


def session():
    if not hasattr(_local, "s"):
        _local.s = http()
    return _local.s


def fetch_image(photo_id, url, token, dest):
    """Télécharge la miniature ; si le lien signé a expiré (ou est absent), en redemande un à l'API Mapillary."""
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


def load_cache(p):
    if not os.path.exists(p):
        return {}
    z = np.load(p, allow_pickle=False)
    return dict(zip(z["ids"].tolist(), z["emb"]))


def save_cache(p, cache):
    ids = np.array(list(cache))
    np.savez(p, ids=ids, emb=np.stack([cache[i] for i in ids]).astype(np.float16))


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
        k = int(v["photos_per_building"])
        # k photos RÉPARTIES sur les distances (une par tranche) : de près on ne voit que le pied d'une tour, de loin on la voit entière
        rows = con.execute(f"""
            WITH cand AS (
              SELECT pb.building_id, p.id AS photo_id, p.url, pb.dist_m
              FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
              WHERE p.source = 'mapillary' AND NOT coalesce(p.is_pano, false)
                AND pb.dist_m BETWEEN ? AND ? AND pb.building_id IN (SELECT id FROM vision_targets)),
            tiles AS (SELECT *, ntile({k}) OVER (PARTITION BY building_id ORDER BY dist_m) AS tile FROM cand),
            pick AS (SELECT *, row_number() OVER (PARTITION BY building_id, tile ORDER BY dist_m) AS rk FROM tiles)
            SELECT building_id, photo_id, url FROM pick WHERE rk = 1""",
                           [v["min_dist_m"], v["max_dist_m"]]).fetchall()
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
            raise RuntimeError("Aucune image téléchargeable (jeton Mapillary absent/invalide ?)")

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

        # ---- embeddings d'images (cache) : on ne calcule que les photos nouvelles
        cpath = path("data", "media", "emb_" + re.sub(r"[^A-Za-z0-9]+", "_", v["model"]) + ".npz")
        cache = load_cache(cpath)
        need = [r for r in rows if r[1] not in cache]
        rec["metrics"]["embeddings_cached"] = len(rows) - len(need)
        bs = v["batch_size"]
        with torch.no_grad():
            for i in range(0, len(need), bs):
                batch, imgs, pids = need[i:i + bs], [], []
                for r in batch:
                    try:
                        imgs.append(Image.open(dests[r[1]]).convert("RGB"))
                        pids.append(r[1])
                    except Exception:  # noqa: BLE001  (image corrompue)
                        continue
                if not imgs:
                    continue
                inp = proc(text=flat, images=imgs, return_tensors="pt", padding=True).to(device)
                inp["pixel_values"] = inp["pixel_values"].to(dtype)
                emb = model(**inp).image_embeds.float().cpu().numpy()
                for pid, e in zip(pids, emb):
                    cache[pid] = e.astype(np.float16)
            if need:
                save_cache(cpath, cache)
            # embeddings des prompts (via un passage avec une image neutre : API stable entre versions)
            inp = proc(text=flat, images=[Image.new("RGB", (224, 224))], return_tensors="pt", padding=True).to(device)
            inp["pixel_values"] = inp["pixel_values"].to(dtype)
            T = model(**inp).text_embeds.float().cpu().numpy()
            scale = float(model.logit_scale.exp())
        log.info("modèle %s sur %s : %d photos, %d embeddings nouveaux", v["model"], device, len(rows), len(need))

        # ---- zero-shot par photo puis par bâtiment ; embedding moyen par bâtiment
        per_b_probs, per_b_embs, per_b_photos = defaultdict(list), defaultdict(list), defaultdict(list)
        for b, pid, _u in rows:
            if pid not in cache:
                continue
            e = cache[pid].astype(np.float32)
            per_b_probs[b].append(softmax(class_logits((scale * e @ T.T)[None, :], owner, len(names)))[0])
            per_b_embs[b].append(e)
            per_b_photos[b].append(pid)
        nv_name = v.get("not_visible_class")
        nv = names.index(nv_name) if nv_name in names else None
        zs, zsv, bemb = {}, {}, {}
        for b, plist in per_b_probs.items():
            cls, proba, P = aggregate(plist, names)
            zs[b] = (cls, proba, len(plist), P)
            if nv is not None:
                c2, p2, P2 = aggregate_visible(plist, names, nv)
                zsv[b] = (c2, p2, len(plist), P2)
                bemb[b] = weighted_mean_embedding(per_b_embs[b], photo_weights(plist, nv))
            else:
                bemb[b] = mean_embedding(per_b_embs[b])
        con.execute("CREATE OR REPLACE TABLE vision_photos (building_id VARCHAR, photo_id VARCHAR)")
        con.executemany("INSERT INTO vision_photos VALUES (?,?)", [(b, p) for b, ps in per_b_photos.items() for p in ps])

        # ---- évaluation des deux méthodes sur les labels humains
        accept = v["accept_proba"]
        results = {"zero_shot": ({b: (c, p) for b, (c, p, _n, _P) in zs.items()},
                                 evaluate({b: (c, p) for b, (c, p, _n, _P) in zs.items()}, labels, accept))}
        if zsv:
            results["zero_shot_vis"] = ({b: (c, p) for b, (c, p, _n, _P) in zsv.items()},
                                        evaluate({b: (c, p) for b, (c, p, _n, _P) in zsv.items()}, labels, accept))
        lab_ids = [b for b in labels if b in bemb and labels[b] not in ("", "je_ne_sais_pas")]
        probe_msg = ""
        if len(lab_ids) < v.get("probe_min_labels", 20):
            probe_msg = f"sonde non entraînée : {len(lab_ids)} labels < {v.get('probe_min_labels', 20)} (audite davantage)"
        else:
            try:
                ys = np.array([labels[b] for b in lab_ids])
                ok_cls = [c for c, n in zip(*np.unique(ys, return_counts=True)) if n >= v.get("probe_min_samples", 3)]
                sel = [i for i, y in enumerate(ys) if y in ok_cls]
                ids_t, y_t = [lab_ids[i] for i in sel], ys[sel]
                X_t = np.stack([bemb[b] for b in ids_t])
                cv = probe_cv(X_t, y_t, C=v["probe_C"])
                if cv is None:
                    probe_msg = "sonde : classes trop rares pour une validation croisée"
                else:
                    cv_pred = {b: (str(c), float(p)) for b, c, p in zip(ids_t, *cv)}
                    all_ids = list(bemb)
                    cls_all, p_all = probe_fit_predict(X_t, y_t, np.stack([bemb[b] for b in all_ids]), C=v["probe_C"])
                    final = {b: (str(c), float(p)) for b, c, p in zip(all_ids, cls_all, p_all)}
                    # évaluation honnête : prédictions de validation croisée pour les bâtiments étiquetés
                    results["probe"] = ({**final, **cv_pred},
                                        evaluate(cv_pred, {b: labels[b] for b in ids_t}, accept))
                    # empilement : sonde (hors-échantillon) + zero-shot + géométrie
                    gids, gX = load_geometry(con, cfg["crs_metric"])
                    gidx = {b: i for i, b in enumerate(gids)}
                    zsrc = zsv or zs
                    extra = lambda ids: np.hstack([  # noqa: E731
                        np.stack([zsrc[b][3] for b in ids]), np.stack([gX[gidx[b]] for b in ids])])
                    scv = stack_cv(X_t, y_t, extra(ids_t), C1=v["probe_C"], C2=v.get("stack_C2", 1.0))
                    if scv is not None:
                        st_cv = {b: (str(c), float(p)) for b, c, p in zip(ids_t, *scv)}
                        cls_s, p_s = stack_fit_predict(X_t, y_t, extra(ids_t), np.stack([bemb[b] for b in all_ids]),
                                                       extra(all_ids), C1=v["probe_C"], C2=v.get("stack_C2", 1.0))
                        st_final = {b: (str(c), float(p)) for b, c, p in zip(all_ids, cls_s, p_s)}
                        results["stack"] = ({**st_final, **st_cv}, evaluate(st_cv, {b: labels[b] for b in ids_t}, accept))
            except ImportError:
                probe_msg = "scikit-learn absent : sonde ignorée"
        if probe_msg:
            rec["warnings"].append(probe_msg)

        # ---- choix de la méthode et porte d'application
        scored = {m: r[1] for m, r in results.items() if r[1].get("n", 0) > 0}
        best = max(scored, key=lambda m: scored[m]["accuracy_ci95"][0]) if scored else "zero_shot"
        pred = results[best][0]
        metrics = {"run_id": RUN_ID, "ts": now(), "model": v["model"], "chosen": best,
                   **{m: r[1] for m, r in results.items()}}
        with open(path("reports", "vision_metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2, ensure_ascii=False)
        rec["metrics"]["eval"] = {m: {k: r[1].get(k) for k in ("n", "accuracy", "accuracy_ci95", "accuracy_when_confident")}
                                  for m, r in results.items()}
        rec["metrics"]["chosen"] = best
        gate_ok, why = False, ""
        if not v.get("apply_requires_audit", True):
            gate_ok = True
        elif best not in scored:
            why = "aucun label humain pour mesurer la qualité (lance audit_score.py)"
        else:
            lo, need_lo = scored[best]["accuracy_ci95"][0], v["min_audited_accuracy"]
            gate_ok = lo >= need_lo
            why = f"méthode {best} : borne basse de l'exactitude mesurée = {lo:.2f} < {need_lo:.2f} exigé (n={scored[best]['n']})"
        rec["metrics"]["applied_to_buildings"] = bool(gate_ok)

        con.execute("""CREATE OR REPLACE TABLE vision_predictions (run_id VARCHAR, building_id VARCHAR, pred_class VARCHAR,
                       proba DOUBLE, n_photos INTEGER, model VARCHAR, method VARCHAR, probs VARCHAR)""")
        base = zsv or zs
        con.executemany("INSERT INTO vision_predictions VALUES (?,?,?,?,?,?,?,?)", [
            (RUN_ID, b, c, p, base[b][2], v["model"], best,
             json.dumps({nm: round(float(x), 3) for nm, x in zip(names, base[b][3])}))
            for b, (c, p) in pred.items() if b in base])
        rec["metrics"]["buildings_predicted"] = len(pred)
        if gate_ok:
            ph = ",".join("?" * len(UNDETERMINED))
            con.execute(f"""UPDATE buildings SET class = p.pred_class, class_method = 'vision_clip',
                                   confidence = round(p.proba * 0.6, 3)
                            FROM vision_predictions p
                            WHERE buildings.id = p.building_id AND p.proba >= ? AND buildings.class IN ({ph})
                              AND buildings.class_method IS DISTINCT FROM 'human'""", [accept, *UNDETERMINED])
        else:
            rec["warnings"].append(f"Prédictions vision NON appliquées ({why}). Table vision_predictions disponible.")
        con.close()


if __name__ == "__main__":
    main()
