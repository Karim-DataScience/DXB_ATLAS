"""Contrôle d'intégrité du moissonnage Mapillary.

Re-télécharge quelques PETITES tuiles (fiables) prises au hasard dans la zone et vérifie que leurs images sont déjà en base.
Rappel < seuil = des images manquent (réponses partielles de l'API sur les grosses tuiles) : relancer
`python src/04_harvest_media.py --refresh` avec une tuile initiale plus fine (config.yaml : media.mapillary_tile_deg).
"""
import os
import random

from common import RUN_ID, bbox, connect, get_logger, http, load_config, now, step, table_exists

URL = "https://graph.mapillary.com/images"
log = get_logger("10_verify_mapillary")


def compare(fetched, in_db):
    """(nombre d'images trouvées en direct, nombre d'entre elles déjà présentes en base)."""
    return len(fetched), len(fetched & in_db)


def main():
    cfg = load_config()
    m, q, b = cfg["media"], cfg["quality"], bbox(cfg)
    with step("10_verify_mapillary") as rec:
        token = os.environ.get("MAPILLARY_TOKEN", "")
        if not token or "xxxx" in token:
            rec["warnings"].append("MAPILLARY_TOKEN absent : vérification ignorée")
            return
        con = connect(cfg)
        if not table_exists(con, "photos"):
            raise RuntimeError("Table photos absente : lance 04_harvest_media.py")
        rnd, size, S = random.Random(42), m.get("verify_tile_deg", 0.0015), http()
        fetched_total = found_total = checked = skipped = 0
        for _ in range(m.get("verify_tiles", 20)):
            w = rnd.uniform(b["west"], b["east"] - size)
            s = rnd.uniform(b["south"], b["north"] - size)
            e, n = w + size, s + size
            r = S.get(URL, params={"access_token": token, "bbox": f"{w},{s},{e},{n}", "limit": 2000, "fields": "id"},
                      timeout=60)
            data = r.json().get("data", []) if r.status_code == 200 else None
            if data is None or len(data) >= 2000:       # erreur ou tuile saturée : verdict impossible
                skipped += 1
                continue
            fetched = {"mly/" + d["id"] for d in data}
            in_db = {x[0] for x in con.execute(
                "SELECT id FROM photos WHERE source = 'mapillary' AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?",
                [w, e, s, n]).fetchall()}
            nf, nd = compare(fetched, in_db)
            fetched_total += nf
            found_total += nd
            checked += 1
        recall = (found_total / fetched_total) if fetched_total else None
        rec["metrics"] = {"tiles_checked": checked, "tiles_skipped": skipped, "images_seen": fetched_total,
                          "images_in_db": found_total, "recall": None if recall is None else round(recall, 3)}
        if recall is None:
            rec["warnings"].append("Aucune image dans les tuiles de contrôle (zone peu couverte ou erreurs API)")
            return
        thr = q.get("mapillary_recall_warn", 0.95)
        status = "ok" if recall >= thr else "warn"
        con.execute("""CREATE TABLE IF NOT EXISTS data_quality (run_id VARCHAR, ts VARCHAR, check_name VARCHAR,
                       value DOUBLE, status VARCHAR, detail VARCHAR)""")
        con.execute("INSERT INTO data_quality VALUES (?,?,?,?,?,?)",
                    [RUN_ID, now(), "mapillary_recall", float(recall), status, f"{found_total}/{fetched_total} images"])
        con.close()
        if status == "warn":
            rec["warnings"].append(f"Mapillary : seulement {recall:.0%} des images des tuiles de contrôle sont en base "
                                   f"({found_total}/{fetched_total}). Relancer 04 (--refresh) avec mapillary_slow_s plus bas, ou essayer --mode vector.")


if __name__ == "__main__":
    main()
