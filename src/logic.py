"""Logique métier en SQL (classification, liaisons), isolée des scripts pour être testable."""
import numpy as np

import calib


def add_area(con, crs):
    con.execute(f"""
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS area_m2 DOUBLE;
    UPDATE buildings SET area_m2 = ST_Area(ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true));
    """)


def classify_buildings(con, use_dewa=False):
    """Classification par règles. class_method trace l'origine (audit + file de revue pour le ML).

    Les hauteurs estimées par GBA (height_source = 'gba') sont IGNORÉES : sur Dubaï elles sous-estiment de ~50 m les hauteurs connues.
    Les hauteurs DEWA (height_source = 'dewa') le sont aussi tant que `use_dewa` est faux (heights.dewa_in_classes) : leur erreur est
    mesurée sur des bâtiments à hauteur connue (échantillon biaisé), pas encore auditée sur les inconnus ; et 08_ml_classify entraîne
    sur les règles de hauteur (fuite).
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
      FROM (SELECT *, CASE WHEN height_source IN ('gba', 'dewa_unreliable') __DEWA__ THEN NULL ELSE height END AS h FROM buildings) b0
    ) c
    WHERE buildings.id = c.id;
    """.replace("__DEWA__", "" if use_dewa else "OR height_source = 'dewa'"))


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


def wikidata_query(b):
    """Requête SPARQL des bâtiments de la boîte `b`. La hauteur est la valeur NORMALISÉE en mètres (psn:), de meilleur rang.

    `wdt:P2048` rendait le nombre brut sans son unité : une hauteur saisie en pieds était lue comme des mètres.
    """
    return f"""
    SELECT ?item ?itemLabel ?loc ?h ?img ?typeLabel WHERE {{
      SERVICE wikibase:box {{ ?item wdt:P625 ?loc .
        bd:serviceParam wikibase:cornerSouthWest "Point({b['west']} {b['south']})"^^geo:wktLiteral ;
                        wikibase:cornerNorthEast "Point({b['east']} {b['north']})"^^geo:wktLiteral . }}
      ?item wdt:P31/wdt:P279* wd:Q41176 .
      OPTIONAL {{ ?item p:P2048 ?st . ?st a wikibase:BestRank ; psn:P2048/wikibase:quantityAmount ?h . }}
      OPTIONAL {{ ?item wdt:P18 ?img }} OPTIONAL {{ ?item wdt:P31 ?type }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,fr,ar". }}
    }}"""


def wikidata_rows(bindings):
    """Résultats SPARQL -> une ligne (qid, label, lon, lat, hauteur_m, image, type) par élément, triées par qid.

    Un élément revient sur plusieurs lignes (plusieurs hauteurs, images, types) : hauteur la plus grande, première image
    et premier type par ordre alphabétique, pour que deux runs donnent le même résultat.
    """
    found = {}
    for x in bindings:
        qid = x["item"]["value"].rsplit("/", 1)[-1]
        e = found.setdefault(qid, {"label": set(), "loc": set(), "h": set(), "img": set(), "typeLabel": set()})
        for key, var in (("label", "itemLabel"), ("loc", "loc"), ("h", "h"), ("img", "img"), ("typeLabel", "typeLabel")):
            if var in x:
                e[key].add(x[var]["value"])
    rows = []
    for qid, e in sorted(found.items()):
        lon, lat = min(e["loc"]).replace("Point(", "").replace(")", "").split()
        rows.append((qid, min(e["label"], default=None), float(lon), float(lat), max(map(float, e["h"]), default=None),
                     min(e["img"], default=None), min(e["typeLabel"], default=None)))
    return rows


def link_landmarks(con, crs, radius):
    """Monument Wikidata -> bâtiment le plus proche ; enrichit nom, hauteur, confiance.

    Déterministe : un repère -> un bâtiment (le plus proche, puis plus petit id) ; un bâtiment -> UN repère (celui qui porte une hauteur d'abord, puis le plus
    proche, puis plus petit qid). Avant (<= 0.7.7), plusieurs repères pouvaient viser le même bâtiment dans un UPDATE ... FROM : DuckDB en retenait un au hasard,
    d'où la hauteur de Six Senses Residences qui valait 516 m (Wikidata) ou 84 m (OSM) d'un run à l'autre. La hauteur Wikidata remplace toujours la hauteur du bâtiment
    (valeur publiée) mais la source devient `wikidata`, pour que ce soit visible dans les rapports.
    """
    con.execute(f"""
    CREATE OR REPLACE TABLE landmark_building AS
    WITH l AS (
      SELECT qid, label, height_m,
             ST_Transform(ST_Point(lon, lat), 'EPSG:4326', '{crs}', always_xy := true) AS pt FROM landmarks),
    b AS (SELECT id, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
    SELECT qid, building_id, dist_m FROM (
      SELECT l.qid, b.id AS building_id, ST_Distance(l.pt, b.g) AS dist_m,
             row_number() OVER (PARTITION BY l.qid ORDER BY ST_Distance(l.pt, b.g), b.id) AS rk
      FROM l JOIN b ON ST_DWithin(l.pt, b.g, {radius})
    ) WHERE rk = 1;

    UPDATE buildings SET
      name   = coalesce(buildings.name, x.label),
      height = coalesce(x.height_m, buildings.height),
      height_source = CASE WHEN x.height_m IS NOT NULL THEN 'wikidata' ELSE buildings.height_source END,
      confidence = least(1.0, coalesce(buildings.confidence, 0.5) + 0.3)
    FROM (SELECT building_id, label, height_m FROM (
            SELECT lb.building_id, l.label, l.height_m,
                   row_number() OVER (PARTITION BY lb.building_id ORDER BY (l.height_m IS NULL), lb.dist_m, lb.qid) AS rk
            FROM landmark_building lb JOIN landmarks l USING (qid)) WHERE rk = 1) x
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


def fill_heights_from_dewa(con, min_pairs=30, min_tol_lower=0.6):
    """Hauteurs depuis les toits de la couche 3D DEWA (table dewa_roofs : une ligne par facette de toit, en lon/lat).

    Par bâtiment, 8 estimateurs de l'altitude du toit : {relative au centre du nœud, absolue} x {médiane, p90, p98, max}, + 3 estimateurs de
    hauteur de prisme (toit - base) quand z_min est disponible.
    La référence de z, l'estimateur et le décalage au sol sont inconnus : on choisit le meilleur contre les hauteurs connues
    (OSM/Overture) puis on ÉTALONNE par régression ROBUSTE (Huber, cf. calib.py : ~10 % de paires aberrantes faussaient les moindres
    carrés). L'estimateur est jugé hors échantillon (validation croisée) sur la part de bâtiments dont l'erreur reste dans
    max(5 m, 15 %) ; la borne basse de Wilson de cette part doit atteindre `min_tol_lower`. Si l'ajustement est mauvais (n < min_pairs,
    borne trop basse, pente hors [0,7 ; 1,4]), `height` n'est PAS modifiée : la valeur brute reste seulement dans `height_dewa`
    (diagnostic). Sinon, les bâtiments sans hauteur connue reçoivent la hauteur étalonnée (source 'dewa'), y compris à la place d'une
    hauteur GBA. Une hauteur connue n'est jamais remplacée.
    """
    cols = [f"z_{ref}_{agg}" for ref in ("rel", "abs") for agg in ("p50", "p90", "p98", "max")]
    sel = ", ".join(f"quantile_cont(r.z_rel{' + r.cz' if ref == 'abs' else ''}, {q}) AS z_{ref}_{agg}"
                    for ref in ("rel", "abs") for agg, q in (("p50", 0.5), ("p90", 0.9), ("p98", 0.98), ("max", 1.0)))
    # La couche DEWA contient des PRISMES (murs + toit plat, 82 % de l'aire en murs, 0 % de pentes : slpk_mesh_check) : z_min est la base de
    # l'entité. Estimateurs « hauteur du prisme » (toit - base), indépendants de l'altitude du sol : h_ent_max / h_ent_p98 (hauteur propre de
    # l'entité la plus haute) et h_span (sommet le plus haut - base la plus basse du bâtiment). Absents si dewa_roofs n'a pas z_min.
    if "z_min" in {r[0] for r in con.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'dewa_roofs'").fetchall()}:
        cols += ["h_ent_max", "h_ent_p98", "h_span"]
        sel += (", max(r.z_rel - r.z_min) AS h_ent_max, quantile_cont(r.z_rel - r.z_min, 0.98) AS h_ent_p98, "
                "max(r.z_rel + r.cz) - min(r.z_min + r.cz) AS h_span")
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE dewa_b AS
    WITH bb AS (SELECT id, geom, ST_XMin(geom) AS x0, ST_XMax(geom) AS x1, ST_YMin(geom) AS y0, ST_YMax(geom) AS y1 FROM buildings)
    SELECT bb.id AS bid, count(*) AS n_facets, sum(r.area_m2) AS roof_area, {sel}
    FROM bb JOIN dewa_roofs r ON r.lon BETWEEN bb.x0 AND bb.x1 AND r.lat BETWEEN bb.y0 AND bb.y1
         AND ST_Contains(bb.geom, ST_Point(r.lon, r.lat))
    GROUP BY bb.id;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_source VARCHAR;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_dewa DOUBLE;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS height_gba DOUBLE;
    ALTER TABLE buildings ADD COLUMN IF NOT EXISTS roof_area_m2 DOUBLE;
    UPDATE buildings SET height_source = 'osm_overture' WHERE height IS NOT NULL AND height_source IS NULL;
    UPDATE buildings SET roof_area_m2 = d.roof_area FROM dewa_b d WHERE buildings.id = d.bid;
    """)
    known = "FROM dewa_b d JOIN buildings b ON b.id = d.bid WHERE b.height_source = 'osm_overture'"
    r = con.execute("SELECT count(*), " + ", ".join(f"regr_r2(b.height, d.{c})" for c in cols) + " " + known).fetchone()
    n = int(r[0] or 0)
    r2_table = {c: (None if v is None else round(v, 3)) for c, v in zip(cols, r[1:])}      # R2 classique : gardé pour comparaison
    tol_table, best, slope, intercept, ev = {}, cols[0], None, None, None
    if n >= 2:
        pairs = np.array(con.execute("SELECT b.height, " + ", ".join(f"d.{c}" for c in cols) + " " + known).fetchall(), dtype=float)
        tol_table = {c: calib.evaluate_estimator(pairs[:, i + 1], pairs[:, 0]) for i, c in enumerate(cols)}
        best = calib.pick_with_burden_of_proof(tol_table)
        ev = tol_table[best]
        slope, intercept = ev["slope"], ev["intercept"]
    r2 = r2_table.get(best)
    good = bool(n >= min_pairs and ev is not None and ev["cv_tol_lower"] >= min_tol_lower and slope is not None and 0.7 <= slope <= 1.4)
    expr = f"{slope} * d.{best} + {intercept}" if good else f"d.{best}"
    con.execute(f"UPDATE buildings SET height_dewa = {expr} FROM dewa_b d WHERE buildings.id = d.bid")
    rm = con.execute("""SELECT sqrt(avg(power(height_dewa - height, 2))), avg(height_dewa - height) FROM buildings
                        WHERE height_source = 'osm_overture' AND height_dewa IS NOT NULL""").fetchone()
    bins = {x[0]: {"n": x[1], "bias": round(x[2], 1), "mae": round(x[3], 1)} for x in con.execute("""
        SELECT CASE WHEN height <= 12 THEN '0-12' WHEN height <= 50 THEN '12-50' WHEN height <= 100 THEN '50-100' ELSE '100+' END,
               count(*), avg(height_dewa - height), avg(abs(height_dewa - height))
        FROM buildings WHERE height_source = 'osm_overture' AND height_dewa IS NOT NULL GROUP BY 1""").fetchall()}
    replaced_gba = filled_null = 0
    if good:
        replaced_gba = con.execute("SELECT count(*) FROM buildings WHERE height_source = 'gba' AND height_dewa > 0").fetchone()[0]
        filled_null = con.execute("SELECT count(*) FROM buildings WHERE height IS NULL AND height_dewa > 0").fetchone()[0]
        con.execute("""UPDATE buildings SET height = height_dewa, height_source = 'dewa'
                       WHERE height_dewa IS NOT NULL AND height_dewa > 0 AND height_source IS DISTINCT FROM 'osm_overture'""")
    return {"dewa_buildings": con.execute("SELECT count(*) FROM dewa_b").fetchone()[0], "known_pairs": n,
            "best_estimator": best, "r2_table": r2_table,
            "tol_table": {c: {k: round(v, 3) for k, v in e.items() if k in ("cv_tol", "cv_tol_lower", "cv_med_ae", "identity_tol")}
                          for c, e in tol_table.items()},
            "cv_tol": None if ev is None else round(ev["cv_tol"], 3), "cv_tol_lower": None if ev is None else round(ev["cv_tol_lower"], 3),
            "cv_med_ae": None if ev is None else round(ev["cv_med_ae"], 1), "cv_gt50": None if ev is None else round(ev["cv_gt50"], 3),
            "cv_tol_spread": None if ev is None else round(ev["cv_tol_spread"], 3),
            "identity_tol": None if ev is None else round(ev["identity_tol"], 3),
            "calibration_slope": None if slope is None else round(slope, 3),
            "calibration_intercept": None if intercept is None else round(intercept, 2),
            "calibration_r2": None if r2 is None else round(r2, 3), "calibrated": good,
            "height_source": "dewa" if good else "non appliquée",
            "rmse_vs_known": None if rm[0] is None else round(rm[0], 2), "bias_vs_known": None if rm[1] is None else round(rm[1], 2),
            "vs_known_by_bin": bins, "replaced_gba": replaced_gba, "filled_null": filled_null}


def export_rows(con):
    """Bâtiments pour l'export 3D : (id, classe, hauteur, source de hauteur, emprise en GeoJSON lon/lat, nom)."""
    return con.execute("""SELECT id, coalesce(class, 'inconnu'), height, coalesce(height_source, CASE WHEN height IS NULL THEN 'aucune' ELSE 'osm_overture' END),
                                 ST_AsGeoJSON(geom), name
                          FROM buildings WHERE geom IS NOT NULL ORDER BY id""").fetchall()


def export_parts(con):
    """Parties de bâtiment pour l'export 3D : {id du bâtiment: (couverture 0-1, [(id, hauteur, hauteur_min, GeoJSON)])}. Couverture = part de l'emprise
    couverte par l'union des parties AVEC hauteur ; repli sur la somme des aires (plafonnée à 1) si l'union échoue."""
    def cover(expr):
        return con.execute(f"""SELECT p.building_id, {expr} FROM building_parts p JOIN buildings b ON b.id = p.building_id
                               WHERE p.geom IS NOT NULL AND b.geom IS NOT NULL AND p.height > 0 GROUP BY p.building_id""").fetchall()
    try:
        cov = dict(cover("least(1.0, ST_Area(ST_Intersection(ST_Union_Agg(p.geom), any_value(b.geom))) / nullif(ST_Area(any_value(b.geom)), 0))"))
    except Exception:                                   # noqa: BLE001 : union invalide ou fonction absente
        cov = dict(cover("least(1.0, sum(ST_Area(p.geom)) / nullif(ST_Area(any_value(b.geom)), 0))"))
    out = {}
    for bid, pid, h, h0, gj in con.execute("""SELECT p.building_id, p.id, p.height, p.min_height, ST_AsGeoJSON(p.geom) FROM building_parts p
                                              WHERE p.geom IS NOT NULL AND p.building_id IN (SELECT id FROM buildings) ORDER BY p.building_id, p.id""").fetchall():
        out.setdefault(bid, (cov.get(bid), []))[1].append((pid, h, h0, gj))
    return out


def parse_height_overrides(lines):
    """CSV de corrections manuelles de hauteur : colonnes `id` ou `name` (au moins une), `height_m`, `note` (libre). Lignes vides et commençant par # ignorées.
    Retourne (liste de (id|None, nom|None, hauteur), [erreurs de lecture])."""
    import csv
    rows, errs = [], []
    body = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    if not body:
        return rows, errs
    for i, r in enumerate(csv.DictReader(body), start=2):
        if None in r:                                    # colonnes en trop : typiquement une virgule décimale non protégée (300,5 lu comme 300)
            errs.append(f"ligne {i} : trop de colonnes (virgule décimale ? écrire 300.5 ou \"300,5\")")
            continue
        bid, name = (r.get("id") or "").strip() or None, (r.get("name") or "").strip() or None
        try:
            h = float((r.get("height_m") or "").replace(",", "."))
        except ValueError:
            errs.append(f"ligne {i} : height_m illisible ({r.get('height_m')!r})")
            continue
        if not (bid or name) or not 1.0 <= h <= 1000.0:
            errs.append(f"ligne {i} : id/name manquant ou hauteur hors de 1-1000 m ({h})")
            continue
        rows.append((bid, name, h))
    return rows, errs


def apply_height_overrides(con, rows):
    """Applique les corrections (dernier mot sur la hauteur : source `manual`). Un `id` prime sur un `name` ; un nom partagé par plusieurs bâtiments est refusé (ambigu).
    Retourne (nb appliquées, [introuvables], [ambigus])."""
    applied, missing, ambiguous = 0, [], []
    for bid, name, h in rows:
        if bid:
            ids = [r[0] for r in con.execute("SELECT id FROM buildings WHERE id = ?", [bid]).fetchall()]
        else:
            ids = [r[0] for r in con.execute("SELECT id FROM buildings WHERE lower(name) = lower(?)", [name]).fetchall()]
        if not ids:
            missing.append(bid or name)
        elif len(ids) > 1:
            ambiguous.append(f"{name} ({len(ids)} bâtiments : utiliser l'id)")
        else:
            con.execute("UPDATE buildings SET height = ?, height_source = 'manual' WHERE id = ?", [h, ids[0]])
            applied += 1
    return applied, missing, ambiguous


def overlap_pairs(con, min_ratio=0.1):
    """Paires d'emprises qui se chevauchent : (id de la plus petite, id de la plus grande, part de la plus petite recouverte, rapport des aires
    petite/grande). Aires en degrés carrés : sans importance pour des rapports. Égalité d'aires : la plus petite est celle de plus petit id."""
    return con.execute("""
        SELECT inner_id, outer_id, ratio, area_ratio FROM (
          SELECT CASE WHEN aa < ab OR (aa = ab AND id_a < id_b) THEN id_a ELSE id_b END AS inner_id,
                 CASE WHEN aa < ab OR (aa = ab AND id_a < id_b) THEN id_b ELSE id_a END AS outer_id,
                 ia / nullif(least(aa, ab), 0) AS ratio, least(aa, ab) / nullif(greatest(aa, ab), 0) AS area_ratio
          FROM (SELECT a.id AS id_a, b.id AS id_b, ST_Area(a.geom) AS aa, ST_Area(b.geom) AS ab,
                       ST_Area(ST_Intersection(a.geom, b.geom)) AS ia
                FROM buildings a JOIN buildings b ON a.id < b.id AND ST_Intersects(a.geom, b.geom)
                WHERE a.geom IS NOT NULL AND b.geom IS NOT NULL)) WHERE ratio >= ? ORDER BY ratio DESC, inner_id""", [min_ratio]).fetchall()


def known_heights_digest(con):
    """(nombre, empreinte) des hauteurs connues OSM/Overture : change si une donnée amont change (hauteur ajoutée, modifiée ou retirée).
    Sert à expliquer un saut de résultat entre deux runs (v0.6.4 : plus haut bâtiment 445 -> 516 m, Ciel Tower 377 -> 366 m, sans ingestion tracée)."""
    n, d = con.execute("SELECT count(*), md5(string_agg(id || ':' || CAST(height AS VARCHAR), ',' ORDER BY id)) FROM buildings "
                       "WHERE height_source = 'osm_overture' AND height IS NOT NULL").fetchone()
    return int(n), (d or "")[:12]


def estimated_podiums(con, min_area=3000.0, min_height=40.0):
    """Socles trop hauts : grande emprise à hauteur seulement estimée (GBA, DEWA) qui contient une tour d'au moins 100 m
    nettement plus haute qu'elle. L'estimation mélange alors socle et tours. Retourne les identifiants."""
    return [r[0] for r in con.execute("""
        WITH t AS (SELECT id, height, height_source, geom, ST_Area(geom) * 100700 * 111000 AS a FROM buildings WHERE geom IS NOT NULL)
        SELECT DISTINCT o.id FROM t o JOIN t i ON i.id <> o.id AND ST_Intersects(o.geom, i.geom)
        WHERE o.a > ? AND o.height > ? AND o.height_source IN ('gba', 'dewa') AND i.height >= 100 AND i.height > o.height * 1.3
              AND i.a < 0.4 * o.a AND ST_Area(ST_Intersection(o.geom, i.geom)) >= 0.8 * ST_Area(i.geom)""", [min_area, min_height]).fetchall()]


def complex_outlines(con, min_area=3000.0, min_height=100.0):
    """Contours de résidence : grande emprise dessinée à la hauteur de ses propres tours, qui sont aussi des bâtiments à part.
    Retenu si des tours intérieures atteignent 90 % de sa hauteur et qu'elles sont au moins deux ou portent son nom
    (« BLVD Heights » contient « BLVD Heights Tower 1 »). Retourne les identifiants."""
    rows = con.execute("""
        WITH t AS (SELECT id, name, height, height_source, geom, ST_Area(geom) * 100700 * 111000 AS a FROM buildings WHERE geom IS NOT NULL)
        SELECT o.id, o.name, o.height, i.name, i.height FROM t o JOIN t i ON i.id <> o.id AND ST_Intersects(o.geom, i.geom)
        WHERE o.a > ? AND o.height >= ? AND coalesce(o.height_source, '') <> 'manual' AND i.height >= 60
              AND i.a < 0.4 * o.a AND ST_Area(ST_Intersection(o.geom, i.geom)) >= 0.8 * ST_Area(i.geom)""", [min_area, min_height]).fetchall()
    from common import table_exists
    detailed = set()          # les contours qui ont des parties (passerelles, volumes) sont déjà dessinés d'après elles
    if table_exists(con, "building_parts"):
        detailed = {r[0] for r in con.execute("SELECT DISTINCT building_id FROM building_parts WHERE height > 0").fetchall()}
    rows = [r for r in rows if r[0] not in detailed]
    inner = {}
    for oid, oname, oh, iname, ih in rows:
        inner.setdefault((oid, oname, oh), []).append((iname, ih))
    out = []
    for (oid, oname, oh), towers in inner.items():
        base = (oname or "").lower().split(" - ")[0].strip()
        named = len(base) >= 4 and any((n or "").lower().startswith(base) for n, _ in towers)
        if max(h for _, h in towers) >= 0.9 * oh and (len(towers) >= 2 or named):
            out.append(oid)
    return sorted(out)


def scene_roads(con):
    from common import table_exists
    """Routes pour l'export 3D : (id, classe, GeoJSON). Rail et ferries (subtype != road) exclus."""
    query = "SELECT id, class, ST_AsGeoJSON(geom) FROM roads r WHERE geom IS NOT NULL AND coalesce(subtype, 'road') = 'road'"
    if table_exists(con, "roads_osm"):       # tunnels OSM (layer < 0) : un tronçon couvert à 70 % par un tunnel (à ~8 m) n'est pas dessiné en surface
        con.execute("""CREATE OR REPLACE TEMP TABLE tunnels AS SELECT ST_Union_Agg(ST_Buffer(geom, 0.00008)) AS g
                       FROM roads_osm WHERE TRY_CAST(layer AS INTEGER) < 0""")
        query += """ AND NOT coalesce((SELECT ST_Length(ST_Intersection(r.geom, t.g)) >= 0.7 * ST_Length(r.geom)
                                       FROM tunnels t WHERE ST_Intersects(r.geom, t.g)), false)"""
    return con.execute(query).fetchall()


def scene_trees(con):
    """Arbres OSM : (lon, lat)."""
    return con.execute("SELECT ST_X(geom), ST_Y(geom) FROM trees WHERE geom IS NOT NULL").fetchall()


def scene_water_outer(con, inner, outer, simplify_deg=0.0002):
    """Eau Overture AUTOUR de la zone : (id, GeoJSON) de l'anneau entre `inner` et `outer` (west, south, east, north), simplifié plus grossièrement (~20 m) : la mer lointaine
    remplace la plaine beige. L'eau de la zone elle-même reste celle de scene_water (fine)."""
    env = "ST_MakeEnvelope(?, ?, ?, ?)"
    return con.execute(f"""SELECT id || '_outer', ST_AsGeoJSON(g) FROM (
                             SELECT id, ST_Simplify(ST_Difference(ST_Intersection(geom, {env}), {env}), ?) AS g FROM water
                             WHERE geom IS NOT NULL AND ST_Intersects(geom, {env}))
                           WHERE g IS NOT NULL AND NOT ST_IsEmpty(g)""", [*outer, *inner, simplify_deg, *outer]).fetchall()


def scene_land(con, west, south, east, north, simplify_deg=0.00002):
    """Usage du sol Overture rogné à la zone et simplifié : (id, sous-type, classe, GeoJSON). Le tri plage/herbe/place est fait côté Python (scene_layers.land_kind)."""
    env = "ST_MakeEnvelope(?, ?, ?, ?)"
    return con.execute(f"""SELECT id, subtype, class, ST_AsGeoJSON(g) FROM (
                             SELECT id, subtype, class, ST_Simplify(ST_Intersection(geom, {env}), ?) AS g FROM land_areas
                             WHERE geom IS NOT NULL AND ST_Intersects(geom, {env}))
                           WHERE g IS NOT NULL AND NOT ST_IsEmpty(g) ORDER BY id""", [west, south, east, north, simplify_deg, west, south, east, north]).fetchall()


def scene_water(con, west, south, east, north, simplify_deg=0.00002):
    """Eau Overture rognée à la zone et simplifiée (~2 m) : (id, GeoJSON). Sans rognage, l'océan entier (milliers de sommets) bloquerait la triangulation."""
    env = "ST_MakeEnvelope(?, ?, ?, ?)"
    return con.execute(f"""SELECT id, ST_AsGeoJSON(g) FROM (
                             SELECT id, ST_Simplify(ST_Intersection(geom, {env}), ?) AS g FROM water
                             WHERE geom IS NOT NULL AND ST_Intersects(geom, {env}))
                           WHERE g IS NOT NULL AND NOT ST_IsEmpty(g)""", [west, south, east, north, simplify_deg, west, south, east, north]).fetchall()
