"""Calcule l'exactitude réelle du ML à partir de l'audit humain et fusionne les labels dans labels/human_labels.csv.

    python src/audit_score.py C:\\Users\\...\\Downloads\\audit_labels.csv
"""
import argparse
import csv
import json
import math
import os
from collections import defaultdict

from common import RUN_ID, now, path, step


def wilson(k, n, z=1.96):
    """Intervalle de confiance à 95 % d'une proportion (fiable même sur un petit échantillon)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - a) / d, (c + a) / d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    args = ap.parse_args()
    with step("audit_score") as rec:
        with open(args.csv, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        done = [r for r in rows if r.get("human_class")]
        labeled = [r for r in done if r["human_class"] != "je_ne_sais_pas"]
        if not labeled:
            raise RuntimeError("Aucun label humain exploitable dans le fichier")
        ok = sum(r["human_class"] == r["ml_class"] for r in labeled)
        lo, hi = wilson(ok, len(labeled))
        per = defaultdict(lambda: [0, 0])
        for r in labeled:
            per[r["ml_class"]][1] += 1
            per[r["ml_class"]][0] += r["human_class"] == r["ml_class"]
        metrics = {"run_id": RUN_ID, "ts": now(), "n_rows": len(rows), "n_labeled": len(labeled),
                   "n_unsure": len(done) - len(labeled), "accuracy": round(ok / len(labeled), 3),
                   "accuracy_ci95": [round(lo, 3), round(hi, 3)],
                   "precision_by_predicted_class": {c: {"n": n, "precision": round(k / n, 3)} for c, (k, n) in per.items()}}
        with open(path("reports", "audit_metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2, ensure_ascii=False)
        if len(labeled) < 30:
            rec["warnings"].append(f"Seulement {len(labeled)} labels : intervalle large, conclusions fragiles")

        store = path("labels", "human_labels.csv")
        merged = {}
        if os.path.exists(store):
            with open(store, encoding="utf-8", newline="") as f:
                merged = {r["building_id"]: r for r in csv.DictReader(f)}
        for r in labeled:
            merged[r["building_id"]] = {"building_id": r["building_id"], "human_class": r["human_class"],
                                        "ml_class": r["ml_class"], "audited_at": now()}
        with open(store, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["building_id", "human_class", "ml_class", "audited_at"])
            w.writeheader()
            w.writerows(sorted(merged.values(), key=lambda r: r["building_id"]))
        rec["metrics"] = {k: metrics[k] for k in ("n_labeled", "n_unsure", "accuracy", "accuracy_ci95")}
        rec["metrics"]["labels_total"] = len(merged)


if __name__ == "__main__":
    main()
