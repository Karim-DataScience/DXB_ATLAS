"""Étape ML (optionnelle) : prédit la classe des bâtiments restés 'inconnu' à partir de leur géométrie.

- Entraînement : bâtiments dont la classe vient d'un tag fiable ('overture_tag') ou d'un label humain ('human'), classes listées dans config.yaml.
  Les classes issues de règles de hauteur (tour) ou d'aire (annexe) sont exclues : elles seraient circulaires.
- Évaluation : validation croisée par blocs spatiaux, comparée à la baseline « classe majoritaire ».
- Application : seulement si probabilité >= ml.accept_proba ; class_method = 'ml_geometry', confiance < 0.5 (reste en revue).
Limite connue : les bâtiments sans tag ne ressemblent pas forcément aux bâtiments tagués (biais de sélection).
"""
import json
import os
from collections import Counter

import numpy as np

from common import RUN_ID, connect, load_config, now, path, step, table_exists
from mlops_tracking import experiment


def main():
    cfg = load_config()
    ml = cfg["ml"]
    crs = cfg["crs_metric"]
    with step("08_ml_classify") as rec:
        try:
            import joblib
            import ml_classify as mc
            import scipy  # noqa: F401
            import sklearn  # noqa: F401
        except ImportError:
            rec["warnings"].append("scikit-learn/scipy absents : étape ignorée (.\\run.ps1 ml)")
            return
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        rows = con.execute(f"""
            WITH g AS (SELECT id, class, class_method, height, num_floors, area_m2,
                              ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
            SELECT id, class, class_method, height, num_floors, area_m2, ST_Perimeter(g),
                   ST_XMax(g) - ST_XMin(g), ST_YMax(g) - ST_YMin(g),
                   ST_X(ST_Centroid(g)), ST_Y(ST_Centroid(g)) FROM g""").fetchall()
        ids, cls, method = [r[0] for r in rows], np.array([r[1] for r in rows]), np.array([r[2] for r in rows])
        col = lambda i: [r[i] for r in rows]  # noqa: E731
        X = mc.build_features(col(5), col(6), col(7), col(8), col(3), col(4), col(9), col(10))
        cx, cy = np.array(col(9)), np.array(col(10))
        # Les bâtiments 'inconnu' n'ont presque jamais hauteur/étages, contrairement aux bâtiments tagués :
        # apprendre dessus fausserait le modèle (décalage de distribution). Désactivé par défaut.
        feat_idx = [i for i, f in enumerate(mc.FEATURES) if ml.get("use_height_floors") or f not in ("height", "floors")]
        X = X[:, feat_idx]

        keep = np.isin(method, ["overture_tag", "human"]) & np.isin(cls, ml["classes"])
        if not ml.get("use_height_floors") and "tour" in ml["classes"]:
            # 'tour' vient d'une règle de hauteur : utilisable seulement si la hauteur n'est PAS une variable (sinon fuite)
            keep |= (method == "height_rule") & (cls == "tour")
        counts = Counter(cls[keep].tolist())
        ok_classes = [c for c, n in counts.items() if n >= ml["min_samples_per_class"]]
        keep &= np.isin(cls, ok_classes)
        rec["metrics"]["train_counts"] = dict(counts)
        if len(ok_classes) < 2:
            rec["warnings"].append(f"Pas assez d'exemples étiquetés par classe : {dict(counts)}")
            return
        blk = ml["spatial_block_m"]
        groups = (np.floor(cx / blk).astype(int) * 100003 + np.floor(cy / blk).astype(int))

        with experiment("building-class-geometry", {"classes": ok_classes, "features": [mc.FEATURES[i] for i in feat_idx], **ml}) as run:
            metrics = mc.train_eval(X[keep], cls[keep], groups[keep])
            run.log_metrics({k: v for k, v in metrics.items() if isinstance(v, float)})
            rec["metrics"]["cv"] = metrics
            with open(path("reports", "ml_metrics.json"), "w", encoding="utf-8") as f:
                json.dump({"run_id": RUN_ID, "ts": now(), **metrics}, f, indent=2)
            if metrics.get("accuracy") is not None and metrics["accuracy"] <= metrics["baseline_accuracy"]:
                rec["warnings"].append("Le modèle ne bat pas la baseline (classe majoritaire) : prédictions NON appliquées")
                return

            unknown = cls == "inconnu"
            if not unknown.any():
                return
            model, pred, proba = mc.fit_predict(X[keep], cls[keep], X[unknown])
            joblib.dump(model, path("models", "building_class.joblib"))
            run.log_artifact(path("models", "building_class.joblib"))

            uid = [ids[i] for i in np.where(unknown)[0]]
            thr = ml["accept_proba"]
            accepted = proba >= thr
            dist = Counter(pred[accepted].tolist())
            rec["metrics"]["proba_quantiles_10_50_90"] = [round(float(np.quantile(proba, q)), 3) for q in (0.1, 0.5, 0.9)]
            rec["metrics"]["accepted_distribution"] = dict(dist)
            if accepted.mean() > 0.9:
                rec["warnings"].append(f"Le modèle accepte {accepted.mean():.0%} des inconnus : biais de sélection probable "
                                       "(les bâtiments sans tag ne ressemblent pas aux bâtiments tagués). Vérifier par audit.")
            if dist and max(dist.values()) / max(int(accepted.sum()), 1) > 0.9:
                rec["warnings"].append(f"Une seule classe domine les prédictions acceptées : {dict(dist)}")
            con.execute("""CREATE OR REPLACE TABLE ml_predictions (run_id VARCHAR, building_id VARCHAR,
                           pred_class VARCHAR, proba DOUBLE, accepted BOOLEAN)""")
            con.executemany("INSERT INTO ml_predictions VALUES (?,?,?,?,?)",
                            [(RUN_ID, b, str(c), float(p), bool(p >= thr)) for b, c, p in zip(uid, pred, proba)])
            gate_ok, why = True, ""
            if ml.get("apply_requires_audit", True):
                gate_ok, why = False, "aucun audit humain (lance 09_audit_sample.py puis audit_score.py)"
                audit_path = path("reports", "audit_metrics_ml.json")
                if not os.path.exists(audit_path):
                    audit_path = path("reports", "audit_metrics.json")
                if os.path.exists(audit_path):
                    with open(audit_path, encoding="utf-8") as f:
                        lo = json.load(f)["accuracy_ci95"][0]
                    need = ml.get("min_audited_accuracy", 0.70)
                    gate_ok = lo >= need
                    why = f"borne basse de l'exactitude auditée = {lo:.2f} < {need:.2f} exigé"
            rec["metrics"]["applied_to_buildings"] = bool(gate_ok)
            if gate_ok:
                con.execute("""UPDATE buildings SET class = p.pred_class, class_method = 'ml_geometry',
                                      confidence = round(p.proba * 0.5, 3)
                               FROM ml_predictions p WHERE buildings.id = p.building_id AND p.accepted""")
            else:
                rec["warnings"].append(f"Prédictions ML NON appliquées ({why}). Elles restent dans la table ml_predictions.")
            rec["metrics"]["predicted_accepted"] = int((proba >= thr).sum())
            rec["metrics"]["predicted_total"] = int(len(proba))
        con.close()


if __name__ == "__main__":
    main()
