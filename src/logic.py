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
      FROM (SELECT *, CASE WHEN height_source IN ('gba', 'dewa_unreliable') THEN NULL ELSE height END AS h FROM buildings) b0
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


def fill_heights_from_dewa(con, min_pairs=30, min_r2=0.7):
    """Hauteurs depuis les toits de la couche 3D DEWA (table dewa_roofs : une ligne par facette de toit, en lon/lat).

    Par bâtiment : percentile 98 de l'altitude des facettes dont le centre est dans l'emprise. L'altitude de référence (relative au
    centre du nœud ou absolue) et le décalage au sol ne sont pas connus : on les ÉTALONNE par régression contre les hauteurs
    connues (OSM/Overture). Si l'ajustement est mauvais (n < min_pairs ou R2 < min_r2), les hauteurs sont marquées
    'dewa_unreliable' (ignorées par la classification). Ne remplace jamais une hauteur connue ; remplace les hauteurs GBA.
    """
    con.execute("""
    CREATE OR REPLACE TEMP TABLE dewa_b AS
    WITH bb AS (SELECT id, geom, ST_XMin(geom) AS x0, ST_XMax(geom) AS x1, ST_YMin(geom) AS y0, ST_YMax(geom) AS y1 FROM buildings)
    SELECT bb.id AS bid, count(*) AS n_facets, sum(r.area_m2) AS roof_area,
           quantile_cont(r.z_rel, 0.98) AS z_rel98, quantile_cont(r.z_rel + r.cz, 0.98) AS z_abs98
    FROM bb JOIN dewa_roofs r ON r.lon BETWEEN bb.x0 AND bb.x1 AND r.lat BETWEEN bb.y0 AND bb.y1
         AND ST_Contains(bb.geom, ST_Point(r.lon, r.lat))
    GROUP BY bb.id;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_source VARCHAR;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_dewa DOUBLE;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS roof_area_m2 DOUBLE;
    UPDATE buildings SET height_source = 'osm_overture' WHERE height IS NOT NULL AND height_source IS NULL;
    UPDATE buildings SET roof_area_m2 = d.roof_area FROM dewa_b d WHERE buildings.id = d.bid;
    """)
    n, r2_rel, r2_abs = con.execute("""SELECT count(*), regr_r2(b.height, d.z_rel98), regr_r2(b.height, d.z_abs98)
        FROM dewa_b d JOIN buildings b ON b.id = d.bid WHERE b.height_source = 'osm_overture'""").fetchone()
    col = "z_abs98" if (r2_abs or 0) > (r2_rel or 0) else "z_rel98"
    slope, intercept, r2 = (None, None, None)
    if n and n >= 2:
        slope, intercept, r2 = con.execute(f"""SELECT regr_slope(b.height, d.{col}), regr_intercept(b.height, d.{col}), regr_r2(b.height, d.{col})
            FROM dewa_b d JOIN buildings b ON b.id = d.bid WHERE b.height_source = 'osm_overture'""").fetchone()
    good = bool(n and n >= min_pairs and r2 is not None and r2 >= min_r2 and slope and slope > 0)
    expr = f"{slope} * d.{col} + {intercept}" if good else f"d.{col}"
    con.execute(f"UPDATE buildings SET height_dewa = {expr} FROM dewa_b d WHERE buildings.id = d.bid")
    rmse = con.execute("""SELECT sqrt(avg(power(b.height_dewa - b.height, 2))), avg(b.height_dewa - b.height)
        FROM buildings b WHERE b.height_source = 'osm_overture' AND b.height_dewa IS NOT NULL""").fetchone()
    src = "dewa" if good else "dewa_unreliable"
    gba_before = con.execute("SELECT count(*) FROM buildings WHERE height_source = 'gba' AND height_dewa IS NOT NULL").fetchone()[0]
    null_before = con.execute("SELECT count(*) FROM buildings WHERE height IS NULL AND height_dewa IS NOT NULL").fetchone()[0]
    con.execute(f"""UPDATE buildings SET height = height_dewa, height_source = '{src}'
                    WHERE height_dewa IS NOT NULL AND height_dewa > 0 AND height_source IS DISTINCT FROM 'osm_overture'""")
    return {"dewa_buildings": con.execute("SELECT count(*) FROM dewa_b").fetchone()[0], "known_pairs": int(n or 0),
            "z_reference": "absolue (centre du nœud + z)" if col == "z_abs98" else "relative au centre du nœud",
            "r2_rel": None if r2_rel is None else round(r2_rel, 3), "r2_abs": None if r2_abs is None else round(r2_abs, 3),
            "calibration_slope": None if slope is None else round(slope, 3),
            "calibration_intercept": None if intercept is None else round(intercept, 2),
            "calibration_r2": None if r2 is None else round(r2, 3), "calibrated": good, "height_source": src,
            "rmse_vs_known": None if rmse[0] is None else round(rmse[0], 2),
            "bias_vs_known": None if rmse[1] is None else round(rmse[1], 2),
            "replaced_gba": gba_before, "filled_null": null_before}
