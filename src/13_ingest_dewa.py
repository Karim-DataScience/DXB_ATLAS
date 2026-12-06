"""Hauteurs de toit depuis la couche 3D DEWA (SLPK « Rooftops3_WM ») -> `height` (source 'dewa'), puis reclassement.

La SLPK ne contient que l'attribut OBJECTID : les hauteurs sont déduites de la GÉOMÉTRIE des toits (facettes triangulaires).
1. lit les nœuds qui touchent la zone, décode les tampons de sommets, extrait une facette par entité (altitude max, aire, position) ;
2. rattache chaque facette au bâtiment qui la contient ; hauteur = percentile 98 de l'altitude des facettes du bâtiment ;
3. ÉTALONNE contre les hauteurs connues (OSM/Overture) par régression ROBUSTE (calib.py) : la référence de z et le décalage au sol sont
   inconnus. Qualité jugée hors échantillon : part des bâtiments à moins de max(5 m, 15 %) ; sa borne basse (Wilson 95 %) doit atteindre
   heights.dewa_min_tol_lower, sinon `height` n'est pas modifiée.
Jamais de remplacement d'une hauteur connue ; remplace les hauteurs GBA. Les classes n'utilisent les hauteurs DEWA que si
heights.dewa_in_classes est vrai (défaut : non, en attente d'un audit sur des bâtiments sans hauteur connue). Résultat mis en cache (empreinte de l'archive + zone).
"""
import argparse
import math
import os
import zipfile

import numpy as np

from common import bbox, connect, get_logger, load_config, path, step, table_exists
from gba import lonlat_to_merc
from i3s_geom import facets, merc_to_lonlat_arrays, node_overlaps, parse_geometry
from inspect_slpk import find_slpk
from logic import known_heights_digest, apply_human_labels, classify_buildings, fill_heights_from_dewa
from slpk import node_ids, read_json, read_member

log = get_logger("13_ingest_dewa")


def extract(zf, b, rec):
    """Facettes de toit de la zone (dédoublonnées entre niveaux de détail : on garde le nœud le plus profond)."""
    layer = read_json(zf, "3dSceneLayer.json")
    schema = layer["store"]["defaultGeometrySchema"]
    ax0, ay0 = lonlat_to_merc(b["west"], b["south"])
    ax1, ay1 = lonlat_to_merc(b["east"], b["north"])
    center, radius, margin = ((ax0 + ax1) / 2, (ay0 + ay1) / 2), math.hypot(ax1 - ax0, ay1 - ay0) / 2, 300.0
    best, n_nodes, n_skipped = {}, 0, 0
    for nid in node_ids(zf):
        node = read_json(zf, f"nodes/{nid}/3dNodeIndexDocument.json") or {}
        mbs = node.get("mbs")
        if not mbs or not node_overlaps(mbs, center, radius):
            continue
        raw = read_member(zf, f"nodes/{nid}/geometries/0.bin")
        if raw is None:
            n_skipped += 1
            continue
        depth = -1 if nid == "root" else nid.count("-")
        n_nodes += 1
        for fid, x, y, zmin, zmax, area, ntri in facets(parse_geometry(raw, schema), mbs[:3]):
            if not (ax0 - margin <= x <= ax1 + margin and ay0 - margin <= y <= ay1 + margin):
                continue
            prev = best.get(fid)
            if prev is None or depth > prev[0]:
                best[fid] = (depth, nid, x, y, zmin, zmax, area, ntri, mbs[2])
    rec["metrics"].update({"nodes_read": n_nodes, "nodes_without_geometry": n_skipped, "facets": len(best)})
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slpk")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    hc = cfg["heights"]
    with step("13_ingest_dewa") as rec:
        try:
            p = find_slpk(cfg, args.slpk)
        except FileNotFoundError:
            rec["warnings"].append("SLPK DEWA introuvable (config slpk.path) : étape ignorée")
            return
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        sig = f"{os.path.getsize(p)}:{int(os.path.getmtime(p))}"
        con.execute("CREATE TABLE IF NOT EXISTS dewa_meta (sig VARCHAR, area VARCHAR)")
        cached = con.execute("SELECT count(*) FROM dewa_meta WHERE sig = ? AND area = ?", [sig, cfg["area"]]).fetchone()[0] > 0
        if cached and table_exists(con, "dewa_roofs") and not args.force:
            rec["metrics"]["dewa_cache"] = True
        else:
            import pyarrow as pa
            with zipfile.ZipFile(p) as zf:
                best = extract(zf, bbox(cfg), rec)
            if not best:
                rec["warnings"].append("Aucune facette de toit dans la zone (la couche DEWA ne couvre peut-être pas cette zone)")
                return
            rows = list(best.items())
            x = np.array([r[1][2] for r in rows])
            y = np.array([r[1][3] for r in rows])
            lon, lat = merc_to_lonlat_arrays(x, y)
            area = np.array([r[1][6] for r in rows]) * np.cos(np.radians(lat)) ** 2      # aire 3857 -> m2 réels
            tbl = pa.table({"fid": pa.array([r[0] for r in rows], pa.int64()), "node": pa.array([r[1][1] for r in rows], pa.string()),
                            "depth": pa.array([r[1][0] for r in rows], pa.int32()), "lon": pa.array(lon, pa.float64()),
                            "lat": pa.array(lat, pa.float64()), "z_min": pa.array([r[1][4] for r in rows], pa.float64()),
                            "z_rel": pa.array([r[1][5] for r in rows], pa.float64()),
                            "cz": pa.array([r[1][8] for r in rows], pa.float64()), "area_m2": pa.array(area, pa.float64()),
                            "ntri": pa.array([r[1][7] for r in rows], pa.int32())})
            cur = con.cursor()
            cur.register("_dewa_batch", tbl)
            cur.execute("CREATE OR REPLACE TABLE dewa_roofs AS SELECT * FROM _dewa_batch")
            cur.unregister("_dewa_batch")
            cur.close()
            con.execute("DELETE FROM dewa_meta WHERE area = ?", [cfg["area"]])
            con.execute("INSERT INTO dewa_meta VALUES (?, ?)", [sig, cfg["area"]])
        stats = fill_heights_from_dewa(con, hc.get("dewa_min_pairs", 30), hc.get("dewa_min_tol_lower", 0.6))
        rec["metrics"].update(stats)
        # diagnostic : DEWA vs hauteurs connues (OSM/Overture UNIQUEMENT : sinon known_height recopierait height_dewa, circulaire)
        diag = path("reports", "dewa_vs_known.csv").replace("\\", "/")
        con.execute(f"""COPY (SELECT b.id, b.name, b.height AS known_height, b.height_gba, b.height_dewa, b.class, b.area_m2, d.n_facets, d.roof_area,
                               d.z_rel_p50, d.z_rel_p90, d.z_rel_p98, d.z_rel_max, d.z_abs_p50, d.z_abs_p90, d.z_abs_p98, d.z_abs_max
                        FROM buildings b JOIN dewa_b d ON d.bid = b.id WHERE b.height_source = 'osm_overture'
                        ORDER BY b.height) TO '{diag}' (HEADER, DELIMITER ',')""")
        # bâtiments à hauteur connue SANS facette DEWA : récents (couche de 2019 ?) ou sans toit exploitable ; à lire avec leurs noms
        gaps = path("reports", "dewa_gaps.csv").replace("\\", "/")
        con.execute(f"""COPY (SELECT b.id, b.name, b.height AS known_height, b.class, b.area_m2 FROM buildings b
                               LEFT JOIN dewa_b d ON d.bid = b.id WHERE b.height_source = 'osm_overture' AND d.bid IS NULL
                               ORDER BY b.height DESC) TO '{gaps}' (HEADER, DELIMITER ',')""")
        try:                                    # bâtiments où « hauteur de prisme » et altitude absolue du toit divergent (ex : 516 m en v0.6.4)
            conf = path("reports", "dewa_height_conflicts.csv").replace("\\", "/")
            con.execute(f"""COPY (SELECT b.id, b.name, b.class, b.height_source, b.height AS height_final, d.z_abs_max, d.h_ent_max, d.h_span, d.n_facets
                                   FROM dewa_b d JOIN buildings b ON b.id = d.bid
                                   WHERE abs(d.h_ent_max - d.z_abs_max) > 5 OR d.h_span > 450 OR d.z_abs_max > 450
                                   ORDER BY greatest(abs(d.h_ent_max - d.z_abs_max), d.h_span) DESC) TO '{conf}' (HEADER, DELIMITER ',')""")
            rec["metrics"]["prism_vs_abs_conflicts"] = con.execute(
                "SELECT count(*) FROM dewa_b WHERE abs(h_ent_max - z_abs_max) > 5 OR h_span > 450 OR z_abs_max > 450").fetchone()[0]
        except Exception as e:                  # noqa: BLE001  (z_min absent du cache : pas de diagnostic)
            rec["warnings"].append(f"diagnostic des conflits prisme/altitude indisponible : {type(e).__name__}")
        rec["metrics"]["known_heights_n"], rec["metrics"]["known_heights_digest"] = known_heights_digest(con)
        rec["metrics"]["known_without_dewa"] = con.execute(
            "SELECT count(*) FROM buildings b LEFT JOIN dewa_b d ON d.bid = b.id WHERE b.height_source = 'osm_overture' AND d.bid IS NULL").fetchone()[0]
        rec["metrics"]["known_ge100_without_dewa"] = con.execute(
            "SELECT count(*) FROM buildings b LEFT JOIN dewa_b d ON d.bid = b.id WHERE b.height_source = 'osm_overture' AND d.bid IS NULL "
            "AND b.height >= 100").fetchone()[0]
        if not stats["calibrated"]:
            rec["warnings"].append(f"Étalonnage DEWA insuffisant ({stats['known_pairs']} paires, {stats['best_estimator']} : part dans la "
                                   f"tolérance {stats['cv_tol']}, borne basse {stats['cv_tol_lower']} < {hc.get('dewa_min_tol_lower', 0.6)}) : "
                                   "`height` NON modifiée. Voir reports/dewa_vs_known.csv")
        use_dewa = bool(hc.get("dewa_in_classes", False))
        rec["metrics"]["dewa_in_classes"] = use_dewa
        # impact potentiel (non appliqué si dewa_in_classes est faux) : inconnus que la hauteur DEWA classerait en tour (>= 100 m)
        rec["metrics"]["unknown_dewa_ge100"] = con.execute(
            "SELECT count(*) FROM buildings WHERE class = 'inconnu' AND height_dewa >= 100 AND height_source IS DISTINCT FROM 'osm_overture'").fetchone()[0]
        classify_buildings(con, use_dewa)
        labels = path("labels", "human_labels.csv")
        if os.path.exists(labels):
            apply_human_labels(con, labels.replace("\\", "/"))
        rec["metrics"]["height_sources"] = dict(con.execute(
            "SELECT coalesce(height_source, 'aucune'), count(*) FROM buildings GROUP BY 1 ORDER BY 2 DESC").fetchall())
        con.close()


if __name__ == "__main__":
    main()
