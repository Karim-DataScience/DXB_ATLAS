"""Étape 4 : relie photos et monuments Wikidata aux bâtiments.

Photo -> bâtiment : on lance un rayon depuis la position de la photo dans la direction de la boussole ;
la 1re emprise touchée (distance min..max) est considérée comme la façade photographiée.
Calculs en mètres (EPSG:32640).
"""
from common import load_config, connect

cfg = load_config()
m = cfg["media"]
crs = cfg["crs_metric"]
con = connect(cfg)

con.execute(f"""
CREATE OR REPLACE TABLE photo_building AS
WITH p AS (
  SELECT id AS photo_id, source, compass_angle,
         ST_Transform(ST_Point(lon, lat), 'EPSG:4326', '{crs}', always_xy := true) AS pt
  FROM photos WHERE compass_angle IS NOT NULL
),
ray AS (
  SELECT photo_id, source, pt,
         ST_MakeLine(pt, ST_Point(ST_X(pt) + {m['link_max_distance_m']} * sin(radians(compass_angle)),
                                  ST_Y(pt) + {m['link_max_distance_m']} * cos(radians(compass_angle)))) AS ray
  FROM p
),
b AS (SELECT id, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
SELECT photo_id, source, building_id, dist_m FROM (
  SELECT ray.photo_id, ray.source, b.id AS building_id, ST_Distance(ray.pt, b.g) AS dist_m,
         row_number() OVER (PARTITION BY ray.photo_id ORDER BY ST_Distance(ray.pt, b.g)) AS rk
  FROM ray JOIN b ON ST_Intersects(ray.ray, b.g)
  WHERE ST_Distance(ray.pt, b.g) >= {m['link_min_distance_m']}
) WHERE rk = 1;
""")
print("photos reliées :", con.execute("SELECT count(*) FROM photo_building").fetchone()[0])

# Wikidata : bâtiment le plus proche dans le rayon -> enrichit nom et hauteur
con.execute(f"""
CREATE OR REPLACE TABLE landmark_building AS
WITH l AS (
  SELECT qid, label, height_m,
         ST_Transform(ST_Point(lon, lat), 'EPSG:4326', '{crs}', always_xy := true) AS pt FROM landmarks),
b AS (SELECT id, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
SELECT qid, building_id, dist_m FROM (
  SELECT l.qid, b.id AS building_id, ST_Distance(l.pt, b.g) AS dist_m,
         row_number() OVER (PARTITION BY l.qid ORDER BY ST_Distance(l.pt, b.g)) AS rk
  FROM l JOIN b ON ST_DWithin(l.pt, b.g, {m['wikidata_link_radius_m']})
) WHERE rk = 1;

UPDATE buildings SET
  name   = coalesce(buildings.name, x.label),
  height = coalesce(x.height_m, buildings.height),
  confidence = least(1.0, coalesce(buildings.confidence, 0.5) + 0.3)
FROM (SELECT lb.building_id, l.label, l.height_m
      FROM landmark_building lb JOIN landmarks l USING (qid)) x
WHERE buildings.id = x.building_id;
""")
print("monuments reliés :", con.execute("SELECT count(*) FROM landmark_building").fetchone()[0])

# Nombre de vues par bâtiment (utile pour prioriser la reconstruction 3D)
con.execute("""
CREATE OR REPLACE VIEW building_coverage AS
SELECT b.id, b.name, b.class, b.height, count(pb.photo_id) AS n_photos
FROM buildings b LEFT JOIN photo_building pb ON pb.building_id = b.id GROUP BY ALL;
""")
print(con.execute("SELECT count(*) FILTER (WHERE n_photos > 0), count(*) FROM building_coverage").fetchone(),
      "(bâtiments avec photo / total)")
