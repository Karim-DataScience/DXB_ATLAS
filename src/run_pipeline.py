"""Orchestrateur : enchaîne les étapes, journalise, continue si une source optionnelle tombe.

    python run_pipeline.py                      # tout
    python run_pipeline.py --steps 03_build_db,05_link_media
    python run_pipeline.py --area pilot_downtown
    python run_pipeline.py --status             # derniers runs
"""
import argparse
import json
import os
import subprocess
import sys

from common import RUN_ID, get_logger, path, step

STEPS = ["01_ingest_overture", "02_ingest_osm", "03_build_db", "12_ingest_heights", "13_ingest_dewa", "04_harvest_media", "10_verify_mapillary",
         "05_link_media", "11_vision_classify", "08_ml_classify", "06_quality_checks", "14_export_3d", "07_manifest"]
OPTIONAL = {"02_ingest_osm", "12_ingest_heights", "13_ingest_dewa", "04_harvest_media", "10_verify_mapillary", "11_vision_classify", "08_ml_classify", "14_export_3d"}      # leur panne dégrade le résultat sans l'arrêter
HERE = os.path.dirname(os.path.abspath(__file__))
log = get_logger("pipeline")


def show_status(n=15):
    p = path("logs", "pipeline_runs.jsonl")
    if not os.path.exists(p):
        print("Aucun run enregistré.")
        return
    rows = [json.loads(line) for line in open(p, encoding="utf-8")][-n:]
    print(f"{'run':<9}{'etape':<22}{'statut':<10}{'duree(s)':<10}details")
    for r in rows:
        detail = r.get("error") or "; ".join(r.get("warnings", []))[:70]
        print(f"{r['run_id']:<9}{r['step']:<22}{r['status']:<10}{r.get('duration_s', ''):<10}{detail}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", help="liste séparée par des virgules")
    ap.add_argument("--skip", help="étapes à ignorer, séparées par des virgules (ex. 11_vision_classify : inutile tant que ses prédictions ne passent pas le seuil de 0,70)")
    ap.add_argument("--area")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        return show_status()
    if a.area:
        os.environ["ATLAS_AREA"] = a.area
    todo = a.steps.split(",") if a.steps else STEPS
    if a.skip:
        skipped = [x.strip() for x in a.skip.split(",") if x.strip()]
        bad = [x for x in skipped if x not in STEPS]
        if bad:
            sys.exit(f"--skip : étapes inconnues {bad}. Disponibles : {STEPS}")
        todo = [x for x in todo if x not in skipped]
    unknown = [s for s in todo if s not in STEPS]
    if unknown:
        sys.exit(f"Étapes inconnues : {unknown}. Disponibles : {STEPS}")

    failed, degraded = [], []
    with step("pipeline") as rec:
        for s in todo:
            log.info("=== %s ===", s)
            rc = subprocess.run([sys.executable, os.path.join(HERE, f"{s}.py")], cwd=HERE).returncode
            if rc == 0:
                continue
            if s in OPTIONAL:
                degraded.append(s)
                log.warning("étape optionnelle en échec : %s (on continue)", s)
            else:
                failed.append(s)
                log.error("étape critique en échec : %s -> arrêt", s)
                break
        rec["metrics"] = {"steps": len(todo), "failed": failed, "optional_failed": degraded}
        rec["warnings"] += [f"étape optionnelle en échec : {s}" for s in degraded]
        if failed:
            raise RuntimeError(f"Pipeline interrompu, étape(s) critique(s) en échec : {failed}")
    log.info("run %s terminé. Détail : python run_pipeline.py --status", RUN_ID)


if __name__ == "__main__":
    main()
