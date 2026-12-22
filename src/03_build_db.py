"""Étape 2 : fusionne Overture + OSM dans DuckDB, déduplique, calcule l'aire, classe par règles."""
import os

from common import connect, geom_from_parquet_expr, load_config, path, pick_name_expr, step
from logic import add_area, apply_human_labels, classify_buildings, enrich_from_osm


def main():
    cfg = load_config()
    area = cfg["area"]
    ov_b = path("data", "raw", f"overture_building_{area}.parquet")
    ov_s = path("data", "raw", f"overture_segment_{area}.parquet")
    osm_b = path("data", "raw", f"osm_buildings_{area}.csv")
    osm_r = path("data", "raw", f"osm_roads_{area}.csv")
    osm_t = path("data", "raw", f"osm_trees_{area}.csv")

    with step("03_build_db") as rec:
        for f in (ov_b, ov_s):
            if not os.path.exists(f):
                raise FileNotFoundError(f"{f} manquant : lance d'abord 01_ingest_overture.py")
        con = connect(cfg)
        con.execute("""DROP TABLE IF EXISTS buildings; DROP TABLE IF EXISTS roads;
                       DROP TABLE IF EXISTS roads_osm; DROP TABLE IF EXISTS trees;
                       DROP TABLE IF EXISTS water; DROP TABLE IF EXISTS building_parts; DROP TABLE IF EXISTS land_areas;""")

        g = geom_from_parquet_expr(con, ov_b)
        name_expr = pick_name_expr(con, ov_b)
        rec["metrics"]["name_expr"] = name_expr
        con.execute(f"""
        CREATE TABLE buildings AS
        SELECT id AS id, 'overture' AS source, id AS source_id,
               class AS raw_class, subtype AS raw_subtype, height, num_floors, {name_expr} AS name,
               {g} AS geom
        FROM read_parquet('{ov_b}');""")
        rec["metrics"]["overture_buildings"] = con.execute("SELECT count(*) FROM buildings").fetchone()[0]

        if os.path.exists(osm_b):
            con.execute(f"""
            CREATE OR REPLACE TEMP TABLE osm_b AS
            SELECT 'osm/' || osm_id AS id, osm_id::VARCHAR AS source_id, ST_GeomFromText(wkt) AS geom,
                   coalesce(nullif(json_extract_string(tags, '$.building'), 'yes'),
                            json_extract_string(tags, '$.amenity'),
                            json_extract_string(tags, '$.tourism')) AS raw_class,
                   json_extract_string(tags, '$.name') AS name,
                   TRY_CAST(json_extract_string(tags, '$.height') AS DOUBLE) AS height,
                   TRY_CAST(json_extract_string(tags, '$."building:levels"') AS INTEGER) AS num_floors
            FROM read_csv('{osm_b}', header=true) WHERE wkt IS NOT NULL;

            INSERT INTO buildings
            SELECT o.id, 'osm', o.source_id, o.raw_class, NULL, o.height, o.num_floors, o.name, o.geom
            FROM osm_b o
            WHERE NOT EXISTS (SELECT 1 FROM buildings b WHERE ST_Intersects(b.geom, o.geom)
                              AND ST_Area(ST_Intersection(b.geom, o.geom)) > 0.5 * ST_Area(o.geom));""")
            rec["metrics"]["osm_added"] = con.execute(
                "SELECT count(*) FROM buildings WHERE source='osm'").fetchone()[0]
            rec["metrics"]["osm_enriched"] = enrich_from_osm(con)
        else:
            rec["warnings"].append("OSM absent : bâtiments = Overture seul (lance 02_ingest_osm.py)")

        add_area(con, cfg["crs_metric"])
        classify_buildings(con)
        labels = path("labels", "human_labels.csv")
        if os.path.exists(labels):
            rec["metrics"]["human_labels_applied"] = apply_human_labels(con, labels.replace("\\", "/"))

        gs = geom_from_parquet_expr(con, ov_s)
        con.execute(f"""CREATE TABLE roads AS
                        SELECT id, 'overture' AS source, subtype, class, {gs} AS geom FROM read_parquet('{ov_s}');""")
        if os.path.exists(osm_r):
            con.execute(f"""CREATE TABLE roads_osm AS
                SELECT 'osm/' || osm_id AS id, 'osm' AS source,
                       json_extract_string(tags,'$.highway') AS class,
                       json_extract_string(tags,'$.bridge') AS bridge,
                       json_extract_string(tags,'$.layer') AS layer, ST_GeomFromText(wkt) AS geom
                FROM read_csv('{osm_r}', header=true) WHERE wkt IS NOT NULL;""")
        if os.path.exists(osm_t):
            con.execute(f"""CREATE TABLE trees AS
                SELECT 'osm/' || osm_id AS id, 'osm' AS source, ST_GeomFromText(wkt) AS geom
                FROM read_csv('{osm_t}', header=true);""")

        ov_w = path("data", "raw", f"overture_water_{area}.parquet")
        if os.path.exists(ov_w):                # eau Overture (décor 3D) : best effort, ne bloque pas la base
            try:
                gw = geom_from_parquet_expr(con, ov_w)
                con.execute(f"CREATE TABLE water AS SELECT id, subtype, class, {gw} AS geom FROM read_parquet('{ov_w}');")
                rec["metrics"]["water"] = con.execute("SELECT count(*) FROM water").fetchone()[0]
            except Exception as e:              # noqa: BLE001
                rec["warnings"].append(f"table water non créée : {type(e).__name__}: {str(e)[:120]}")
        try:                                    # usage du sol Overture (land_use + land) : plages, herbe, places piétonnes ; best effort, colonnes absentes = NULL
            made = False
            for typ in ("land_use", "land"):
                f_land = path("data", "raw", f"overture_{typ}_{area}.parquet")
                if not os.path.exists(f_land):
                    continue
                cols = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{f_land}')").fetchall()}
                sub = "CAST(subtype AS VARCHAR)" if "subtype" in cols else "CAST(NULL AS VARCHAR)"
                cl = "CAST(class AS VARCHAR)" if "class" in cols else "CAST(NULL AS VARCHAR)"
                gl = geom_from_parquet_expr(con, f_land)
                head = "INSERT INTO land_areas" if made else "CREATE TABLE land_areas AS"
                con.execute(f"{head} SELECT id, '{typ}' AS layer, {sub} AS subtype, {cl} AS class, {gl} AS geom FROM read_parquet('{f_land}');")
                made = True
            if made:
                rec["metrics"]["land_areas"] = con.execute("SELECT count(*) FROM land_areas").fetchone()[0]
        except Exception as e:                  # noqa: BLE001
            rec["warnings"].append(f"table land_areas non créée : {type(e).__name__}: {str(e)[:120]}")
        ov_p = path("data", "raw", f"overture_building_part_{area}.parquet")
        if os.path.exists(ov_p):                # parties de bâtiment (podium, tour) : best effort, colonnes absentes = NULL
            try:
                cols = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{ov_p}')").fetchall()}
                sel = ", ".join(c if c in cols else f"NULL AS {c}" for c in ("building_id", "height", "min_height", "roof_shape"))
                gp = geom_from_parquet_expr(con, ov_p)
                con.execute(f"CREATE TABLE building_parts AS SELECT id, {sel}, {gp} AS geom FROM read_parquet('{ov_p}');")
                rec["metrics"]["building_parts"] = con.execute("SELECT count(*) FROM building_parts").fetchone()[0]
                rec["metrics"]["building_parts_linked"] = con.execute(
                    "SELECT count(*) FROM building_parts WHERE building_id IN (SELECT id FROM buildings)").fetchone()[0]
            except Exception as e:              # noqa: BLE001
                rec["warnings"].append(f"table building_parts non créée : {type(e).__name__}: {str(e)[:120]}")
        rec["metrics"]["buildings"] = con.execute("SELECT count(*) FROM buildings").fetchone()[0]
        rec["metrics"]["roads"] = con.execute("SELECT count(*) FROM roads").fetchone()[0]
        rec["metrics"]["classes"] = dict(con.execute(
            "SELECT class, count(*) FROM buildings GROUP BY 1 ORDER BY 2 DESC").fetchall())
        con.close()


if __name__ == "__main__":
    main()
