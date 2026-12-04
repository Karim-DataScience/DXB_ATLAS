"""Logique métier en SQL (classification, liaisons), isolée des scripts pour être testable."""


def add_area(con, crs):
    con.execute(f"""
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS area_m2 DOUBLE;
    UPDATE buildings SET area_m2 = ST_Area(ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true));
    """)


def classify_buildings(con):
    """Classification par règles. class_method trace l'origine (audit + file de revue pour le ML).

    Les hauteurs estimées par GBA (height_source = 'gba') sont IGNORÉES : sur Dubaï elles sous-estiment de ~50 m les hauteurs connues.
    """
    con.execute("""
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS class VARCHAR;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS class_method VARCHAR;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS confidence DOUBLE;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_source VARCHAR;
    UPDATE buildings SET height_source = 'osm_overture' WHERE height IS NOT NULL AND height_source IS NULL;
    UPDATE buildings SET class = struct_extract(c.r, 'cls'), class_method = struct_extract(c.r, 'method'),
      confidence = struct_extract(c.r, 'conf')
    FROM (
      SELECT id, CASE
        WHEN coalesce(h,0) >= 100 OR coalesce(num_floors,0) >= 30
          THEN {'cls':'tour','method':'height_rule','conf':0.8}
        WHEN lower(coalesce(raw_class,'')) IN ('mosque','church','temple','religious','place_of_worship')
          OR lower(coalesce(raw_subtype,'')) = 'religious'
          THEN {'cls':'religieux','method':'overture_tag','conf':0.8}
        WHEN lower(coalesce(raw_class,'')) IN ('house','detached','semidetached_house','villa','bungalow','residential_house')
          THEN {'cls':'villa_maison','method':'overture_tag','conf':0.7}
        WHEN lower(coalesce(raw_class,'')) IN ('apartments','dormitory')
          THEN {'cls':'immeuble_residentiel','method':'overture_tag','conf':0.7}
        WHEN (lower(coalesce(raw_subtype,'')) = 'residential' AND coalesce(num_floors,0) >= 5)
          OR (lower(coalesce(raw_class,'')) = 'residential' AND coalesce(num_floors,0) >= 5)
          THEN {'cls':'immeuble_residentiel','method':'floors_rule','conf':0.6}
        WHEN lower(coalesce(raw_class,'')) IN ('commercial','office','retail','hotel','supermarket','mall',
             'school','university','college','hospital','government','public','civic','train_station','kindergarten',
             'restaurant','bank','cafe','fast_food','pharmacy','clinic','police','fire_station','library',
             'cinema','marketplace','hostel','guest_house','theatre','bus_station')
          OR lower(coalesce(raw_subtype,'')) IN ('commercial','education','medical','civic')
          THEN {'cls':'commercial_public','method':'overture_tag','conf':0.7}
        WHEN lower(coalesce(raw_class,'')) IN ('industrial','warehouse','factory')
          OR lower(coalesce(raw_subtype,'')) = 'industrial'
          THEN {'cls':'industriel','method':'overture_tag','conf':0.7}
        WHEN lower(coalesce(raw_class,'')) = 'construction'
          THEN {'cls':'chantier','method':'overture_tag','conf':0.7}
        WHEN lower(coalesce(raw_class,'')) IN ('garage','garages','shed','roof','carport','kiosk','hut','service','parking')
          THEN {'cls':'annexe','method':'overture_tag','conf':0.6}
        WHEN coalesce(area_m2, 1e9) < 25
          THEN {'cls':'annexe','method':'geometry_rule','conf':0.5}
        WHEN lower(coalesce(raw_class,'')) = 'residential' AND num_floors BETWEEN 1 AND 3 AND area_m2 < 1500
          THEN {'cls':'villa_maison','method':'floors_rule','conf':0.5}
        WHEN lower(coalesce(raw_class,'')) = 'residential'
          THEN {'cls':'residentiel_indetermine','method':'overture_tag','conf':0.5}
        WHEN h > 12 AND h < 100
          THEN {'cls':'immeuble_indetermine','method':'height_rule','conf':0.4}
        WHEN num_floors BETWEEN 5 AND 29
          THEN {'cls':'immeuble_indetermine','method':'floors_rule','conf':0.5}
        WHEN h > 0 AND h <= 12 AND area_m2 BETWEEN 60 AND 1500
          THEN {'cls':'villa_maison','method':'geometry_rule','conf':0.4}
        WHEN num_floors BETWEEN 1 AND 3 AND area_m2 BETWEEN 60 AND 1500
          THEN {'cls':'villa_maison','method':'floors_rule','conf':0.4}
        ELSE {'cls':'inconnu','method':'none','conf':0.2}
      END AS r
      FROM (SELECT *, CASE WHEN height_source = 'gba' THEN NULL ELSE height END AS h FROM buildings) b0
    ) c
    WHERE buildings.id = c.id;
    """)


def link_photos(con, crs, max_d, min_d):
    """Photo -> 1re emprise touchée par le rayon issu de la position + angle de boussole."""
    con.execute(f"""
    CREATE OR REPLACE TABLE photo_building AS
    WITH p AS (
      SELECT id AS photo_id, source, compass_angle,
             ST_Transform(ST_Point(lon, lat), 'EPSG:4326', '{crs}', always_xy := true) AS pt
      FROM photos WHERE compass_angle IS NOT NULL
    ),
    ray AS (
      SELECT photo_id, source, pt,
             ST_MakeLine(pt, ST_Point(ST_X(pt) + {max_d} * sin(radians(compass_angle)),
                                      ST_Y(pt) + {max_d} * cos(radians(compass_angle)))) AS ray
      FROM p
    ),
    b AS (SELECT id, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
    SELECT photo_id, source, building_id, dist_m FROM (
      SELECT ray.photo_id, ray.source, b.id AS building_id, ST_Distance(ray.pt, b.g) AS dist_m,
             row_number() OVER (PARTITION BY ray.photo_id ORDER BY ST_Distance(ray.pt, b.g)) AS rk
      FROM ray JOIN b ON ST_Intersects(ray.ray, b.g)
      WHERE ST_Distance(ray.pt, b.g) >= {min_d}
    ) WHERE rk = 1;
    """)
    return con.execute("SELECT count(*) FROM photo_building").fetchone()[0]


def link_landmarks(con, crs, radius):
    """Monument Wikidata -> bâtiment le plus proche ; enrichit nom, hauteur, confiance."""
    con.execute(f"""
    CREATE OR REPLACE TABLE landmark_building AS
    WITH l AS (
      SELECT qid, label, height_m,
             ST_Transform(ST_Point(lon, lat), 'EPSG:4326', '{crs}', always_xy := true) AS pt FROM landmarks),
    b AS (SELECT id, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
    SELECT qid, building_id, dist_m FROM (
      SELECT l.qid, b.id AS building_id, ST_Distance(l.pt, b.g) AS dist_m,
             row_number() OVER (PARTITION BY l.qid ORDER BY ST_Distance(l.pt, b.g)) AS rk
      FROM l JOIN b ON ST_DWithin(l.pt, b.g, {radius})
    ) WHERE rk = 1;

    UPDATE buildings SET
      name   = coalesce(buildings.name, x.label),
      height = coalesce(x.height_m, buildings.height),
      confidence = least(1.0, coalesce(buildings.confidence, 0.5) + 0.3)
    FROM (SELECT lb.building_id, l.label, l.height_m
          FROM landmark_building lb JOIN landmarks l USING (qid)) x
    WHERE buildings.id = x.building_id;
    """)
    return con.execute("SELECT count(*) FROM landmark_building").fetchone()[0]


def enrich_from_osm(con):
    """Overture reprend déjà la plupart des emprises OSM : l'apport d'OSM est dans ses TAGS.

    Pour chaque bâtiment Overture, on complète classe brute, nom, hauteur, étages à partir des polygones OSM
    qui le recouvrent à plus de 50 % (valeurs Overture conservées si présentes ; 'yes' ignoré).
    Nécessite la table temporaire osm_b (id, raw_class, name, height, num_floors, geom). Retourne le nombre enrichi.
    """
    con.execute("""
    CREATE OR REPLACE TEMP TABLE osm_enrich AS
    SELECT bid, max(nullif(raw_class, 'yes')) AS raw_class, max(name) AS name,
           max(height) AS height, max(num_floors) AS num_floors
    FROM (
      SELECT b.id AS bid, o.raw_class, o.name, o.height, o.num_floors,
             ST_Area(ST_Intersection(b.geom, o.geom)) AS inter, ST_Area(o.geom) AS oa,
             row_number() OVER (PARTITION BY o.id ORDER BY ST_Area(ST_Intersection(b.geom, o.geom)) DESC) AS rk
      FROM osm_b o JOIN buildings b ON b.source = 'overture' AND ST_Intersects(b.geom, o.geom)
    ) WHERE rk = 1 AND inter > 0.5 * oa
    GROUP BY bid;

    UPDATE buildings SET
      raw_class  = coalesce(buildings.raw_class, m.raw_class),
      name       = coalesce(buildings.name, m.name),
      height     = coalesce(buildings.height, m.height),
      num_floors = coalesce(buildings.num_floors, m.num_floors)
    FROM osm_enrich m WHERE buildings.id = m.bid;
    """)
    return con.execute("SELECT count(*) FROM osm_enrich").fetchone()[0]


def apply_human_labels(con, csv_path):
    """Applique les labels issus de l'audit (CSV : building_id, human_class). Priorité absolue, confiance 1.0."""
    con.execute(f"""
    UPDATE buildings SET class = l.human_class, class_method = 'human', confidence = 1.0
    FROM (SELECT building_id, human_class FROM read_csv('{csv_path}', header=true)
          WHERE human_class IS NOT NULL AND human_class NOT IN ('', 'je_ne_sais_pas')) l
    WHERE buildings.id = l.building_id;
    """)
    return con.execute("SELECT count(*) FROM buildings WHERE class_method = 'human'").fetchone()[0]


def fill_heights_from_gba(con, min_overlap=0.5):
    """Complète `height` avec la table gba_heights (geom EPSG:4326, height, var). Ne remplace jamais une hauteur connue.

    Retourne des statistiques, dont l'écart GBA - hauteurs connues sur les bâtiments qui ont les deux (qualité réelle sur la zone).
    """
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE gba_match AS
    SELECT bid, height, var FROM (
      SELECT b.id AS bid, g.height, g.var,
             ST_Area(ST_Intersection(b.geom, g.geom)) / NULLIF(ST_Area(b.geom), 0) AS ov,
             row_number() OVER (PARTITION BY b.id ORDER BY ST_Area(ST_Intersection(b.geom, g.geom)) DESC) AS rk
      FROM buildings b JOIN gba_heights g ON ST_Intersects(b.geom, g.geom)
      WHERE g.height IS NOT NULL AND g.height > 0)
    WHERE rk = 1 AND ov >= {float(min_overlap)};
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_source VARCHAR;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_gba DOUBLE;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_gba_var DOUBLE;
    UPDATE buildings SET height_source = 'osm_overture' WHERE height IS NOT NULL AND height_source IS NULL;
    UPDATE buildings SET height_gba = m.height, height_gba_var = m.var FROM gba_match m WHERE buildings.id = m.bid;
    """)
    n_known, mae, rmse, bias = con.execute("""
        SELECT count(*), avg(abs(height_gba - height)), sqrt(avg(power(height_gba - height, 2))), avg(height_gba - height)
        FROM buildings WHERE height IS NOT NULL AND height_gba IS NOT NULL AND height_source = 'osm_overture'""").fetchone()
    bins = {r[0]: {"n": r[1], "bias": round(r[2], 1), "mae": round(r[3], 1)} for r in con.execute("""
        SELECT CASE WHEN height <= 12 THEN '0-12' WHEN height <= 50 THEN '12-50' WHEN height <= 100 THEN '50-100' ELSE '100+' END,
               count(*), avg(height_gba - height), avg(abs(height_gba - height))
        FROM buildings WHERE height IS NOT NULL AND height_gba IS NOT NULL AND height_source = 'osm_overture' GROUP BY 1""").fetchall()}
    before = con.execute("SELECT count(*) FROM buildings WHERE height IS NULL").fetchone()[0]
    con.execute("UPDATE buildings SET height = height_gba, height_source = 'gba' WHERE height IS NULL AND height_gba IS NOT NULL")
    after = con.execute("SELECT count(*) FROM buildings WHERE height IS NULL").fetchone()[0]
    return {"gba_matched": con.execute("SELECT count(*) FROM gba_match").fetchone()[0], "height_filled": before - after,
            "height_null_after": after, "vs_known_n": int(n_known or 0),
            "vs_known_mae": round(mae, 2) if mae is not None else None,
            "vs_known_rmse": round(rmse, 2) if rmse is not None else None,
            "vs_known_bias": round(bias, 2) if bias is not None else None, "vs_known_by_bin": bins}
