"""Calcule l'exactitude réelle du ML à partir de l'audit humain et fusionne les labels dans labels/human_labels.csv.

    python src/audit_score.py                      # cherche audit_labels*.csv dans Téléchargements (le plus récent)
    python src/audit_score.py C:\\chemin\\audit_labels.csv
Dossiers explorés : ~/Downloads, ~/Téléchargements, config.yaml (audit.search_dirs), reports/.
"""
import argparse
import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path

from common import ROOT, RUN_ID, get_logger, load_config, now, path, step


def wilson(k, n, z=1.96):
    """Intervalle de confiance à 95 % d'une proportion (fiable même sur un petit échantillon)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - a) / d, (c + a) / d)


def resolve_source(rows, cli_source=None, meta=None):
    """Origine des prédictions auditées : colonne `source` du CSV > option --source > dernier échantillon généré (09) > « unknown ».

    Ne jamais retomber sur « ml » par défaut : en v0.6.7, un export sans colonne `source` (audit de 81 bâtiments issus de la VISION) a écrasé
    audit_metrics_ml.json, la porte d'application du ML géométrique. « unknown » n'alimente aucune porte.
    Retourne (source, d'où elle vient)."""
    vals = {r.get("source") for r in rows if r.get("source")}
    if len(vals) > 1:
        raise ValueError(f"Le CSV mélange plusieurs sources : {sorted(vals)}")
    if vals:
        return vals.pop(), "colonne source du CSV"
    if cli_source:
        return cli_source, "option --source"
    if meta and meta.get("source") in ("vision", "ml"):
        return meta["source"], "reports/audit_sample_meta.json (dernier échantillon généré)"
    return "unknown", "source indéterminée"


def read_meta():
    p = path("reports", "audit_sample_meta.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None


def count_new(labeled, existing):
    """Nombre de labels du fichier absents du magasin, ou dont la classe a changé."""
    return sum(1 for r in labeled if r["building_id"] not in existing
               or existing[r["building_id"]].get("human_class") != r["human_class"])


def search_dirs(cfg):
    extra = [Path(d) for d in cfg.get("audit", {}).get("search_dirs", [])]
    return [Path.home() / "Downloads", Path.home() / "Téléchargements", *extra, Path(ROOT) / "reports"]


def find_audit_csv(dirs):
    """Tous les audit_labels*.csv trouvés, du plus récent au plus ancien."""
    found = []
    for d in dirs:
        try:
            found += [p for p in Path(d).glob("audit_labels*.csv") if p.is_file()]
        except OSError:
            continue
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", help="chemin du CSV exporté ; sinon recherche automatique")
    ap.add_argument("--source", choices=["vision", "ml"], help="origine des prédictions auditées si le CSV n'a pas de colonne `source`")
    ap.add_argument("--labeler", default="human",
                    help="qui a étiqueté : `human` (défaut, toi) ou le nom d'un annotateur IA (ia_claude, ia_chatgpt...) : ses étiquettes vont "
                         "dans labels/ai_labels.csv, jamais dans human_labels.csv, et n'alimentent aucune porte d'application")
    args = ap.parse_args()
    log = get_logger("audit_score")
    with step("audit_score") as rec:
        if args.csv:
            src = Path(args.csv)
        else:
            dirs = search_dirs(load_config())
            found = find_audit_csv(dirs)
            if not found:
                raise FileNotFoundError("Aucun audit_labels*.csv trouvé dans : " + " ; ".join(str(d) for d in dirs))
            src = found[0]
            log.info("fichier retenu (le plus récent) : %s", src)
            if len(found) > 1:
                rec["warnings"].append(f"{len(found)} fichiers audit_labels trouvés, le plus récent est utilisé : {src}")
        with open(src, encoding="utf-8-sig", newline="") as f:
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
        source, src_from = resolve_source(labeled, args.source, read_meta())
        if source == "unknown":
            rec["warnings"].append("Origine des prédictions inconnue (pas de colonne `source`, pas de --source, pas d'échantillon récent) : "
                                   "aucune porte d'application n'est alimentée. Relance avec --source vision ou --source ml.")
        else:
            log.info("source des prédictions auditées : %s (%s)", source, src_from)
        metrics = {"run_id": RUN_ID, "ts": now(), "source": source, "n_rows": len(rows), "n_labeled": len(labeled),
                   "n_unsure": len(done) - len(labeled), "accuracy": round(ok / len(labeled), 3),
                   "accuracy_ci95": [round(lo, 3), round(hi, 3)],
                   "precision_by_predicted_class": {c: {"n": n, "precision": round(k / n, 3), "wilson_lower": round(wilson(k, n)[0], 3)}
                                                     for c, (k, n) in per.items()}}
        if args.labeler == "human":
            names = [f"audit_metrics_{source}.json"] + (["audit_metrics.json"] if source == "ml" else [])
        else:                                   # mesure contre une IA : informative, ne doit alimenter aucune porte
            names = [f"audit_metrics_{source}_{args.labeler}.json"]
        for name in names:                      # audit_metrics.json (ancien nom) = porte d'application du ML géométrique
            with open(path("reports", name), "w", encoding="utf-8") as f:
                json.dump(metrics, f, indent=2, ensure_ascii=False)
        if len(labeled) < 30:
            rec["warnings"].append(f"Seulement {len(labeled)} labels : intervalle large, conclusions fragiles")

        if args.labeler != "human":
            import labels_tool
            ai_path = path("labels", "ai_labels.csv")
            ai_rows, added, replaced = labels_tool.import_ai(labels_tool.read_rows(ai_path), done, args.labeler)
            labels_tool.write_rows(ai_path, labels_tool.AI_FIELDS, ai_rows)
            rec["metrics"] = {"labeler": args.labeler, "n_labeled": len(labeled), "n_unsure": len(done) - len(labeled),
                              "n_new_labels": added + replaced, "accuracy_vs_ai": metrics["accuracy"], "accuracy_ci95": metrics["accuracy_ci95"]}
            rec["warnings"].append(f"Étiquettes de l'annotateur IA {args.labeler} : rangées dans labels/ai_labels.csv (pas dans human_labels.csv) ; "
                                   "la mesure contre une IA n'alimente aucune porte d'application.")
            return
        store = path("labels", "human_labels.csv")
        merged = {}
        if os.path.exists(store):
            with open(store, encoding="utf-8", newline="") as f:
                merged = {r["building_id"]: r for r in csv.DictReader(f)}
        n_new = count_new(labeled, merged)
        rec["metrics"]["n_new_labels"] = n_new
        if n_new == 0:
            rec["warnings"].append(
                "AUCUN nouveau label : ce fichier a déjà été importé. Ouvre reports/audit_sample.html, étiquette les bâtiments, "
                "clique sur « Exporter », PUIS relance audit_score.")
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
