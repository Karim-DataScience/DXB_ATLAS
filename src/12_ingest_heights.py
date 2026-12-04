"""Hauteurs des bâtiments : complète `height` (83 % de valeurs manquantes) avec GlobalBuildingAtlas, puis reclasse.

Lit data/raw/gba/LoD1_GeoJSON/*.geojson (produits par `python src/fetch_gba.py`), en flux, filtrés sur la zone ; apparie chaque
bâtiment au polygone GBA qui le recouvre le plus (>= heights.min_overlap) ; ne remplace JAMAIS une hauteur déjà connue
(height_source = 'gba' pour les autres). Mesure aussi l'écart GBA vs hauteurs connues (biais, MAE, RMSE) : la qualité réelle sur Dubaï.
Hauteurs GBA : modélisées (RMSE annoncée de 1,5 à 8,9 m selon le continent), licence CC BY-NC 4.0.
"""
import glob
import hashlib
import os

from common import ROOT, bbox, connect, get_logger, load_config, path, step, table_exists
from gba import geometry_to_wkt, iter_features
from logic import apply_human_labels, classify_buildings, fill_heights_from_gba

log = get_logger("12_ingest_heights")


def signature(files):
    h = hashlib.sha1()
    for f in sorted(files):
        st = os.stat(f)
        h.update(f"{f}:{st.st_size}:{int(st.st_mtime)}".encode())
    return h.hexdigest()


def main():
    cfg = load_config()
    hc = cfg["heights"]
    with step("12_ingest_heights") as rec:
        files = sorted(glob.glob(os.path.join(ROOT, *hc["gba_dir"].split("/"), "LoD1_GeoJSON", "**", "*.geojson"),
                                 recursive=True))
        if not files:
            rec["warnings"].append("Aucun fichier GBA : lance `python src\\fetch_gba.py` (plusieurs Go, voir docs/HEIGHTS.md)")
            return
        try:
            import ijson  # noqa: F401
            import pyarrow as pa
        except ImportError:
            rec["warnings"].append("ijson/pyarrow absents : pip install -r requirements.txt")
            return
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        sig = signature(files)
        con.execute("CREATE TABLE IF NOT EXISTS gba_meta (sig VARCHAR, area VARCHAR)")
        cached = con.execute("SELECT count(*) FROM gba_meta WHERE sig = ? AND area = ?", [sig, cfg["area"]]).fetchone()[0] > 0
        if cached and table_exists(con, "gba_heights"):
            rec["metrics"]["gba_cache"] = True
        else:
            b = bbox(cfg)
            src, gid, hts, var, wkt = [], [], [], [], []
            for f in files:
                for feat in iter_features(f, b):
                    p, w = feat.get("properties") or {}, geometry_to_wkt(feat["geometry"])
                    if w is None:
                        continue
                    h = p.get("height")
                    src.append(p.get("source"))
                    gid.append(None if p.get("id") is None else str(p.get("id")))
                    hts.append(float(h) if isinstance(h, (int, float)) and h > 0 else None)
                    var.append(float(p["var"]) if isinstance(p.get("var"), (int, float)) else None)
                    wkt.append(w)
            rec["metrics"]["gba_features_in_area"] = len(wkt)
            if not wkt:
                rec["warnings"].append("Aucune entité GBA dans la zone : vérifier la tuile (heights.tile) et la zone (area)")
                return
            tbl = pa.table({"source": pa.array(src, pa.string()), "id": pa.array(gid, pa.string()),
                            "height": pa.array(hts, pa.float64()), "var": pa.array(var, pa.float64()),
                            "wkt": pa.array(wkt, pa.string())})
            cur = con.cursor()
            cur.register("_gba_batch", tbl)
            cur.execute("""CREATE OR REPLACE TABLE gba_heights AS
                           SELECT source, id, height, var, ST_GeomFromText(wkt) AS geom FROM _gba_batch""")
            cur.unregister("_gba_batch")
            cur.close()
            con.execute("DELETE FROM gba_meta WHERE area = ?", [cfg["area"]])
            con.execute("INSERT INTO gba_meta VALUES (?, ?)", [sig, cfg["area"]])
        stats = fill_heights_from_gba(con, hc.get("min_overlap", 0.5))
        rec["metrics"].update(stats)
        # les hauteurs ont changé : on recalcule les classes, puis on réapplique les labels humains (priorité absolue)
        classify_buildings(con)
        labels = path("labels", "human_labels.csv")
        if os.path.exists(labels):
            apply_human_labels(con, labels.replace("\\", "/"))
        rec["metrics"]["classes"] = dict(con.execute("SELECT class, count(*) FROM buildings GROUP BY 1 ORDER BY 2 DESC").fetchall())
        if stats.get("vs_known_n", 0) >= 30 and stats.get("vs_known_rmse", 0) > 8.9:
            rec["warnings"].append(f"Hauteurs GBA peu fiables ici : RMSE {stats['vs_known_rmse']:.1f} m, biais {stats['vs_known_bias']:+.1f} m "
                                   f"vs hauteurs connues (par tranche : {stats.get('vs_known_by_bin')}). Non utilisées pour classer.")
        con.close()


if __name__ == "__main__":
    main()
