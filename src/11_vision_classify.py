"""Classification des façades par CLIP à partir des photos Mapillary reliées aux bâtiments.

Banc d'essai : plusieurs *variantes de sélection de photos* (config vision.variants : plus proches vs réparties en distance,
image entière vs recadrée sur le bâtiment visé) x plusieurs *méthodes* (vision.methods : zero_shot, probe, zero_shot_vis, stack),
toutes évaluées sur les MÊMES bâtiments étiquetés (comparaison appariée) avec intervalle de confiance à 95 %.
La meilleure cellule (borne basse de l'IC) est retenue ; ses prédictions ne sont écrites dans `class` que si cette borne atteint
vision.min_audited_accuracy. Sinon elles restent dans vision_predictions.
Avec peu de labels (< 100) les intervalles sont larges : ne conclus pas sur des écarts de quelques points.
Les embeddings sont mis en cache (data/media/emb_*.npz), y compris ceux des images recadrées.
"""
import argparse
import csv
import gc
import json
import os
import re
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from common import RUN_ID, connect, get_logger, http, load_config, now, path, step, table_exists
from ml_classify import load_geometry
from vision_clip import (aggregate, aggregate_visible, class_logits, crop_box, evaluate, mcnemar_exact, mean_embedding,
                         photo_weights, polygon_points, probe_cv, probe_fit_predict, softmax, stack_cv, stack_fit_predict,
                         weighted_mean_embedding)

log = get_logger("11_vision_classify")
_local = threading.local()
UNDETERMINED = ("inconnu", "immeuble_indetermine", "residentiel_indetermine")
DEFAULT_VARIANT = {"name": "near3_80", "mode": "nearest", "k": 3, "min_dist_m": 8, "max_dist_m": 80, "crop": False}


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


def select_rows(con, var):
    """Photos d'une variante : (bâtiment, photo, url, lon, lat, cap, WKT du bâtiment)."""
    k = int(var["k"])
    rank = ("row_number() OVER (PARTITION BY building_id ORDER BY dist_m) AS rk" if var["mode"] == "nearest" else
            f"ntile({k}) OVER (PARTITION BY building_id ORDER BY dist_m) AS rk")
    final = f"pk_.rk <= {k}" if var["mode"] == "nearest" else "pk_.pk = 1"   # spread : 1re photo de chaque tranche de distance
    return con.execute(f"""
        WITH cand AS (
          SELECT pb.building_id, p.id AS photo_id, p.url, p.lon, p.lat, p.compass_angle, pb.dist_m
          FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
          WHERE p.source = 'mapillary' AND NOT coalesce(p.is_pano, false)
            AND pb.dist_m BETWEEN ? AND ? AND pb.building_id IN (SELECT id FROM vision_targets)),
        ranked AS (SELECT *, {rank} FROM cand),
        picked AS (SELECT *, row_number() OVER (PARTITION BY building_id, rk ORDER BY dist_m) AS pk FROM ranked)
        SELECT pk_.building_id, pk_.photo_id, pk_.url, pk_.lon, pk_.lat, pk_.compass_angle, ST_AsText(b.geom)
        FROM picked pk_ JOIN buildings b ON b.id = pk_.building_id
        WHERE {final}""",
                       [var["min_dist_m"], var["max_dist_m"]]).fetchall()


def load_image(Image, ImageOps, file, box):
    """Image entière, ou fenêtre horizontale [x0, x1] recadrée puis complétée en carré (les tours sont hautes et étroites)."""
    img = Image.open(file).convert("RGB")
    if box is None:
        return img
    w, h = img.size
    x0, x1 = int(box[0] * w), max(int(box[1] * w), int(box[0] * w) + 8)
    img = img.crop((x0, 0, min(x1, w), h))
    side = max(img.size)
    return ImageOps.pad(img, (side, side), color=(114, 114, 114))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="tous les bâtiments ayant une photo")
    ap.add_argument("--limit", type=int, help="limiter le nombre de bâtiments (test rapide)")
    args = ap.parse_args()
    cfg = load_config()
    v = cfg["vision"]
    variants = v.get("variants") or [DEFAULT_VARIANT]
    methods = v.get("methods", ["zero_shot", "probe"])
    with step("11_vision_classify") as rec:
        try:
            import torch
            from PIL import Image, ImageOps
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
        var_rows = {var["name"]: select_rows(con, var) for var in variants}
        if args.limit:
            keep = set(sorted({r[0] for r in var_rows[variants[0]["name"]]})[: args.limit])
            var_rows = {n: [r for r in rows if r[0] in keep] for n, rows in var_rows.items()}
        all_rows = [r for rows in var_rows.values() for r in rows]
        if not all_rows:
            rec["warnings"].append("Aucune photo exploitable pour les bâtiments ciblés")
            return
        rec["metrics"]["buildings_targeted"] = len({r[0] for r in all_rows})
        rec["metrics"]["photos_selected"] = len({r[1] for r in all_rows})

        # ---- téléchargement (cache disque) : union des photos de toutes les variantes
        token = os.environ.get("MAPILLARY_TOKEN", "")
        url_of = {r[1]: r[2] for r in all_rows}
        dests = {pid: path("data", "media", "mapillary", pid.split("/")[-1] + ".jpg") for pid in url_of}
        with ThreadPoolExecutor(max_workers=v["download_workers"]) as ex:
            flags = list(ex.map(lambda pid: fetch_image(pid, url_of[pid], token, dests[pid]), list(url_of)))
        have = {pid for pid, ok in zip(url_of, flags) if ok}
        rec["metrics"]["photos_downloaded"] = len(have)
        if not have:
            raise RuntimeError("Aucune image téléchargeable (jeton Mapillary absent/invalide ?)")

        # ---- éléments par variante : (bâtiment, clé de cache), et travaux d'embedding (clé -> photo, fenêtre)
        jobs, items = {}, {}
        for var in variants:
            items[var["name"]] = []
            for b, pid, _u, lon, lat, heading, wkt in var_rows[var["name"]]:
                if pid not in have:
                    continue
                box, key = None, pid
                if var.get("crop"):
                    box = crop_box(lon, lat, heading, polygon_points(wkt), fov=v.get("fov_deg", 75.0))
                    if box is None:
                        continue                                  # bâtiment hors champ : photo mal reliée
                    key = f"{pid}|{box[0]:.2f}-{box[1]:.2f}"
                jobs.setdefault(key, (pid, box))
                items[var["name"]].append((b, key))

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

        # ---- embeddings (cache) : seulement les images / fenêtres nouvelles
        cpath = path("data", "media", "emb_" + re.sub(r"[^A-Za-z0-9]+", "_", v["model"]) + ".npz")
        cache = load_cache(cpath)
        need = [k for k in jobs if k not in cache]
        rec["metrics"]["embeddings_cached"] = len(jobs) - len(need)
        bs = v["batch_size"]
        with torch.no_grad():
            for bi, i in enumerate(range(0, len(need), bs)):
                keys, imgs = [], []
                for key in need[i:i + bs]:
                    pid, box = jobs[key]
                    try:
                        imgs.append(load_image(Image, ImageOps, dests[pid], box))
                        keys.append(key)
                    except Exception:  # noqa: BLE001  (image corrompue)
                        continue
                if not imgs:
                    continue
                inp = proc(text=flat, images=imgs, return_tensors="pt", padding=True).to(device)
                inp["pixel_values"] = inp["pixel_values"].to(dtype)
                emb = model(**inp).image_embeds.float().cpu().numpy()
                for key, e in zip(keys, emb):
                    cache[key] = e.astype(np.float16)
                del imgs, inp, emb
                if bi % 50 == 49:                                   # cache sauvegardé régulièrement : un plantage (mémoire) ne fait plus perdre des heures de calcul
                    save_cache(cpath, cache)
                    gc.collect()
            if need:
                save_cache(cpath, cache)
            inp = proc(text=flat, images=[Image.new("RGB", (224, 224))], return_tensors="pt", padding=True).to(device)
            inp["pixel_values"] = inp["pixel_values"].to(dtype)
            T = model(**inp).text_embeds.float().cpu().numpy()
            scale = float(model.logit_scale.exp())
        log.info("modèle %s sur %s : %d embeddings nouveaux", v["model"], device, len(need))

        # ---- banc d'essai : variantes x méthodes
        accept = v["accept_proba"]
        nv_name = v.get("not_visible_class")
        nv = names.index(nv_name) if nv_name in names else None
        gids = gX = None
        if "stack" in methods:
            try:
                gids, gX = load_geometry(con, cfg["crs_metric"])
                gidx = {b: i for i, b in enumerate(gids)}
            except Exception as ex:  # noqa: BLE001
                rec["warnings"].append(f"empilement ignoré (géométrie indisponible : {type(ex).__name__})")
        cells = {}                                   # "variante/méthode" -> {"pred", "eval", "n_photos", "probs", "variant"}
        for var in variants:
            probs, embs = defaultdict(list), defaultdict(list)
            for b, key in items[var["name"]]:
                if key in cache:
                    e = cache[key].astype(np.float32)
                    probs[b].append(softmax(class_logits((scale * e @ T.T)[None, :], owner, len(names)))[0])
                    embs[b].append(e)
            zs, zsv, bemb, bemb_w = {}, {}, {}, {}
            for b, plist in probs.items():
                c, p, P = aggregate(plist, names)
                zs[b] = (c, p, len(plist), P)
                bemb[b] = mean_embedding(embs[b])
                if nv is not None and "zero_shot_vis" in methods:
                    c2, p2, P2 = aggregate_visible(plist, names, nv)
                    zsv[b] = (c2, p2, len(plist), P2)
                    bemb_w[b] = weighted_mean_embedding(embs[b], photo_weights(plist, nv))

            def cell(name, pred, ev, base):
                cells[f"{var['name']}/{name}"] = {"pred": pred, "eval": ev, "variant": var["name"],
                                                  "n_photos": {b: base[b][2] for b in base},
                                                  "probs": {b: base[b][3] for b in base}}
            plain = {b: (c, p) for b, (c, p, _n, _P) in zs.items()}
            if "zero_shot" in methods:
                cell("zero_shot", plain, plain, zs)
            if zsv:
                vis = {b: (c, p) for b, (c, p, _n, _P) in zsv.items()}
                cell("zero_shot_vis", vis, vis, zsv)
            lab_ids = [b for b in labels if b in bemb and labels[b] not in ("", "je_ne_sais_pas")]
            if len(lab_ids) < v.get("probe_min_labels", 20) or not ({"probe", "stack"} & set(methods)):
                continue
            try:
                ys = np.array([labels[b] for b in lab_ids])
                ok_cls = [c for c, n in zip(*np.unique(ys, return_counts=True)) if n >= v.get("probe_min_samples", 3)]
                sel = [i for i, y in enumerate(ys) if y in ok_cls]
                ids_t, y_t = [lab_ids[i] for i in sel], ys[sel]
                E = bemb_w if bemb_w else bemb
                X_t = np.stack([E[b] for b in ids_t])
                all_ids = list(E)
                cv = probe_cv(X_t, y_t, C=v["probe_C"])
                if cv is None:
                    continue
                cv_pred = {b: (str(c), float(p)) for b, c, p in zip(ids_t, *cv)}
                cls_all, p_all = probe_fit_predict(X_t, y_t, np.stack([E[b] for b in all_ids]), C=v["probe_C"])
                final = {b: (str(c), float(p)) for b, c, p in zip(all_ids, cls_all, p_all)}
                if "probe" in methods:
                    cell("probe", {**final, **cv_pred}, cv_pred, zsv or zs)
                if "stack" in methods and gX is not None:
                    zsrc = zsv or zs

                    def extra(ids, zsrc=zsrc):
                        return np.hstack([np.stack([zsrc[b][3] for b in ids]), np.stack([gX[gidx[b]] for b in ids])])
                    scv = stack_cv(X_t, y_t, extra(ids_t), C1=v["probe_C"], C2=v.get("stack_C2", 1.0))
                    if scv is not None:
                        st_cv = {b: (str(c), float(p)) for b, c, p in zip(ids_t, *scv)}
                        cls_s, p_s = stack_fit_predict(X_t, y_t, extra(ids_t), np.stack([E[b] for b in all_ids]),
                                                       extra(all_ids), C1=v["probe_C"], C2=v.get("stack_C2", 1.0))
                        st_final = {b: (str(c), float(p)) for b, c, p in zip(all_ids, cls_s, p_s)}
                        cell("stack", {**st_final, **st_cv}, st_cv, zsv or zs)
            except ImportError:
                rec["warnings"].append("scikit-learn absent : sonde/empilement ignorés")

        # ---- évaluation APPARIÉE : mêmes bâtiments étiquetés pour toutes les cellules
        valid = {b for b, c in labels.items() if c not in ("", "je_ne_sais_pas")}
        common = set(valid)
        for c in cells.values():
            common &= set(c["eval"])
        paired = len(common) >= 15
        if not paired and cells:
            rec["warnings"].append(f"Comparaison non appariée (seulement {len(common)} bâtiments étiquetés communs)")
        metrics_cells = {}
        for name, c in cells.items():
            lab = {b: labels[b] for b in (common if paired else valid)}
            metrics_cells[name] = evaluate(c["eval"], lab, accept)
        scored = {n: m for n, m in metrics_cells.items() if m.get("n", 0) > 0}
        best = max(scored, key=lambda n: scored[n]["accuracy_ci95"][0]) if scored else next(iter(cells), None)
        # tests de McNemar (appariés) de chaque cellule contre la référence : seul moyen de savoir si un écart est réel
        tests, base_key = {}, v.get("baseline_cell") or ("near3_80/zero_shot" if "near3_80/zero_shot" in cells else next(iter(cells), None))
        if paired and base_key in cells:
            ids = sorted(common)

            def correct(name):
                return [cells[name]["eval"][b][0] == labels[b] for b in ids]
            ref = correct(base_key)
            for name in cells:
                if name != base_key:
                    p, only_cell, only_ref = mcnemar_exact(correct(name), ref)
                    tests[name] = {"p": round(p, 4), "only_cell_correct": only_cell, "only_baseline_correct": only_ref}
        report = {"run_id": RUN_ID, "ts": now(), "model": v["model"], "chosen": best, "paired_n": len(common) if paired else None,
                  "tests_vs_baseline": {"baseline": base_key, "n": len(common) if paired else None, "cells": tests,
                                        "note": "McNemar exact, bilatéral ; plusieurs comparaisons : corriger (Holm) avant de conclure"},
                  "cells": metrics_cells}
        with open(path("reports", "vision_metrics.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        rec["metrics"]["chosen"] = best
        rec["metrics"]["paired_n"] = report["paired_n"]
        rec["metrics"]["eval"] = {n: {k: m.get(k) for k in ("n", "accuracy", "accuracy_ci95")} for n, m in metrics_cells.items()}

        # ---- porte d'application + écriture
        gate_ok, why = False, ""
        if not v.get("apply_requires_audit", True):
            gate_ok = True
        elif best not in scored:
            why = "aucun label humain pour mesurer la qualité (lance audit_score.py)"
        else:
            lo, need_lo = scored[best]["accuracy_ci95"][0], v["min_audited_accuracy"]
            gate_ok = lo >= need_lo
            why = f"{best} : borne basse de l'exactitude mesurée = {lo:.2f} < {need_lo:.2f} exigé (n={scored[best]['n']})"
        rec["metrics"]["applied_to_buildings"] = bool(gate_ok)
        if best is None:
            con.close()
            return
        chosen = cells[best]
        con.execute("CREATE OR REPLACE TABLE vision_photos (building_id VARCHAR, photo_id VARCHAR)")
        con.executemany("INSERT INTO vision_photos VALUES (?,?)",
                        sorted({(b, k.split("|")[0]) for b, k in items[chosen["variant"]]}))
        con.execute("""CREATE OR REPLACE TABLE vision_predictions (run_id VARCHAR, building_id VARCHAR, pred_class VARCHAR,
                       proba DOUBLE, n_photos INTEGER, model VARCHAR, method VARCHAR, probs VARCHAR)""")
        con.executemany("INSERT INTO vision_predictions VALUES (?,?,?,?,?,?,?,?)", [
            (RUN_ID, b, c, p, chosen["n_photos"].get(b, 0), v["model"], best,
             json.dumps({nm: round(float(x), 3) for nm, x in zip(names, chosen["probs"].get(b, np.zeros(len(names))))}))
            for b, (c, p) in chosen["pred"].items()])
        rec["metrics"]["buildings_predicted"] = len(chosen["pred"])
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
