"""Étape 4 : relie photos et monuments Wikidata aux bâtiments (calculs en mètres, EPSG:32640)."""
import os

from common import connect, load_config, path, step, table_exists
from logic import apply_height_overrides, link_landmarks, link_photos, parse_height_overrides


def main():
    cfg = load_config()
    m, crs = cfg["media"], cfg["crs_metric"]
    with step("05_link_media") as rec:
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        if not table_exists(con, "photos"):
            con.execute("""CREATE TABLE photos (id VARCHAR PRIMARY KEY, source VARCHAR, lon DOUBLE, lat DOUBLE,
              compass_angle DOUBLE, captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN);""")
        if not table_exists(con, "landmarks"):
            con.execute("""CREATE TABLE landmarks (qid VARCHAR PRIMARY KEY, label VARCHAR, lon DOUBLE, lat DOUBLE,
              height_m DOUBLE, image VARCHAR, type_label VARCHAR);""")
        rec["metrics"]["photos_total"] = con.execute("SELECT count(*) FROM photos").fetchone()[0]
        rec["metrics"]["photos_linked"] = link_photos(con, crs, m["link_max_distance_m"], m["link_min_distance_m"])
        rec["metrics"]["landmarks_total"] = con.execute("SELECT count(*) FROM landmarks").fetchone()[0]
        rec["metrics"]["landmarks_linked"] = link_landmarks(con, crs, m["wikidata_link_radius_m"])
        ov_path = path("labels", "height_overrides.csv")              # corrections manuelles : dernier mot sur la hauteur, après Wikidata
        if os.path.exists(ov_path):
            with open(ov_path, encoding="utf-8-sig") as f:
                ov_rows, ov_errs = parse_height_overrides(f.read().splitlines())
            n_ok, ov_missing, ov_amb = apply_height_overrides(con, ov_rows)
            rec["metrics"].update({"height_overrides_applied": n_ok, "height_overrides_missing": ov_missing, "height_overrides_ambiguous": ov_amb})
            for msg in ov_errs + [f"correction sans bâtiment : {x}" for x in ov_missing] + [f"correction ambiguë : {x}" for x in ov_amb]:
                rec["warnings"].append(f"height_overrides.csv : {msg}")
        con.execute("""CREATE OR REPLACE VIEW building_coverage AS
            SELECT b.id, b.name, b.class, b.confidence, b.height, count(pb.photo_id) AS n_photos
            FROM buildings b LEFT JOIN photo_building pb ON pb.building_id = b.id GROUP BY ALL;""")
        # File de revue (active learning) : bâtiments peu fiables avec le plus de photos
        con.execute("""CREATE OR REPLACE VIEW review_queue AS
            SELECT * FROM building_coverage WHERE confidence < 0.5 ORDER BY n_photos DESC, confidence ASC;""")
        rec["metrics"]["buildings_with_photo"] = con.execute(
            "SELECT count(*) FROM building_coverage WHERE n_photos > 0").fetchone()[0]
        con.close()


if __name__ == "__main__":
    main()
