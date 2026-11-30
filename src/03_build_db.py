"""Étape 2 : fusionne Overture + OSM dans DuckDB, déduplique, classe selon la taxonomie."""
import os
from common import load_config, connect, path, geom_from_parquet_expr

cfg = load_config()
area = cfg["area"]
con = connect(cfg)

ov_b = path("data", "raw", f"overture_building_{area}.parquet")
ov_s = path("data", "raw", f"overture_segment_{area}.parquet")
osm_b = path("data", "raw", f"osm_buildings_{area}.csv")
osm_r = path("data", "raw", f"osm_roads_{area}.csv")
osm_t = path("data", "raw", f"osm_trees_{area}.csv")

con.execute("DROP TABLE IF EXISTS buildings; DROP TABLE IF EXISTS roads; DROP TABLE IF EXISTS trees;")

# ---- Bâtiments : Overture d'abord (source prioritaire) -------------------------------------
g = geom_from_parquet_expr(con, ov_b)
con.execute(f"""
CREATE TABLE buildings AS
SELECT id AS id, 'overture' AS source, id AS source_id,
       class AS raw_class, subtype AS raw_subtype,
       height, num_floors, names.primary AS name,
       {g} AS geom
FROM read_parquet('{ov_b}');
""")

# ---- OSM : ajoute seulement les bâtiments absents d'Overture (recouvrement < 50 %) ----------
if os.path.exists(osm_b):
    con.execute(f"""
    CREATE TEMP TABLE osm_b AS
    SELECT 'osm/' || osm_id AS id, osm_id::VARCHAR AS source_id,
           ST_GeomFromText(wkt) AS geom,
           json_extract_string(tags, '$.building') AS raw_class,
           json_extract_string(tags, '$.name') AS name,
           TRY_CAST(json_extract_string(tags, '$.height') AS DOUBLE) AS height,
           TRY_CAST(json_extract_string(tags, '$."building:levels"') AS INTEGER) AS num_floors
    FROM read_csv('{osm_b}', header=true)
    WHERE wkt IS NOT NULL;

    INSERT INTO buildings
    SELECT o.id, 'osm', o.source_id, o.raw_class, NULL, o.height, o.num_floors, o.name, o.geom
    FROM osm_b o
    WHERE NOT EXISTS (
        SELECT 1 FROM buildings b
        WHERE ST_Intersects(b.geom, o.geom)
          AND ST_Area(ST_Intersection(b.geom, o.geom)) > 0.5 * ST_Area(o.geom)
    );
    """)

# ---- Classification initiale (règles) : sera affinée par satellite + photos ------------------
con.execute("""
ALTER TABLE buildings ADD COLUMN IF NOT EXISTS class VARCHAR;
ALTER TABLE buildings ADD COLUMN IF NOT EXISTS confidence DOUBLE;
UPDATE buildings SET
  class = CASE
    WHEN height >= 100 OR num_floors >= 30                                  THEN 'tour'
    WHEN lower(coalesce(raw_class,'')) IN ('mosque','church','temple','religious','place_of_worship')
      OR lower(coalesce(raw_subtype,'')) = 'religious'                      THEN 'religieux'
    WHEN lower(coalesce(raw_class,'')) IN ('house','detached','semidetached_house','villa','bungalow','residential_house')
                                                                            THEN 'villa_maison'
    WHEN lower(coalesce(raw_class,'')) IN ('apartments','dormitory')
      OR (lower(coalesce(raw_subtype,'')) = 'residential' AND coalesce(num_floors,0) >= 5)
                                                                            THEN 'immeuble_residentiel'
    WHEN lower(coalesce(raw_class,'')) IN ('commercial','office','retail','hotel','supermarket','mall')
      OR lower(coalesce(raw_subtype,'')) IN ('commercial','education','medical','civic')
                                                                            THEN 'commercial_public'
    WHEN lower(coalesce(raw_class,'')) IN ('industrial','warehouse','factory')
      OR lower(coalesce(raw_subtype,'')) = 'industrial'                     THEN 'industriel'
    WHEN lower(coalesce(raw_class,'')) = 'construction'                     THEN 'chantier'
    ELSE 'inconnu' END,
  confidence = CASE WHEN raw_class IS NOT NULL OR raw_subtype IS NOT NULL OR height IS NOT NULL
                    THEN 0.6 ELSE 0.2 END;
""")

# ---- Routes ----------------------------------------------------------------------------------
gs = geom_from_parquet_expr(con, ov_s)
con.execute(f"""
CREATE TABLE roads AS
SELECT id, 'overture' AS source, subtype, class, {gs} AS geom
FROM read_parquet('{ov_s}');
""")
if os.path.exists(osm_r):
    con.execute(f"""
    CREATE TABLE roads_osm AS
    SELECT 'osm/' || osm_id AS id, 'osm' AS source,
           json_extract_string(tags,'$.highway') AS class,
           json_extract_string(tags,'$.bridge') AS bridge,
           json_extract_string(tags,'$.layer') AS layer,
           ST_GeomFromText(wkt) AS geom
    FROM read_csv('{osm_r}', header=true) WHERE wkt IS NOT NULL;
    """)

# ---- Arbres ----------------------------------------------------------------------------------
if os.path.exists(osm_t):
    con.execute(f"""
    CREATE TABLE trees AS
    SELECT 'osm/' || osm_id AS id, 'osm' AS source, ST_GeomFromText(wkt) AS geom
    FROM read_csv('{osm_t}', header=true);
    """)

for t in ["buildings", "roads", "trees"]:
    try:
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    except Exception:
        pass
print(con.execute("SELECT class, count(*) n FROM buildings GROUP BY 1 ORDER BY n DESC").fetchall())
