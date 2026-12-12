"""Tests de la logique SQL sur de petites données synthétiques (pas de réseau, hors installation de l'extension spatial)."""
import logic

CRS = "EPSG:32640"


def square(lon, lat, d=0.0002):
    return (f"POLYGON(({lon} {lat},{lon + d} {lat},{lon + d} {lat + d},{lon} {lat + d},{lon} {lat}))")


def make_buildings(con, rows):
    con.execute("""CREATE TABLE buildings (id VARCHAR, raw_class VARCHAR, raw_subtype VARCHAR, height DOUBLE,
                   num_floors INTEGER, name VARCHAR, geom GEOMETRY)""")
    for r in rows:
        con.execute("INSERT INTO buildings VALUES (?,?,?,?,?,?, ST_GeomFromText(?))", r)


def classes(con):
    return dict(con.execute("SELECT id, class FROM buildings").fetchall())


def test_classification_rules(con):
    big, small = square(55.14, 25.08, 0.0003), square(55.15, 25.08, 0.00002)
    make_buildings(con, [
        ("tower", None, None, 250.0, None, None, big),
        ("mosque", "mosque", None, 15.0, None, None, big),
        ("villa", "villa", None, 8.0, None, None, big),
        ("tower_by_floors", None, None, None, 40, None, big),
        ("annex", None, None, None, None, None, small),
        ("unk", None, None, None, None, None, big),
    ])
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    c = classes(con)
    assert c["tower"] == "tour" and c["tower_by_floors"] == "tour"
    assert c["mosque"] == "religieux"
    assert c["villa"] == "villa_maison"
    assert c["annex"] == "annexe"
    assert c["unk"] == "inconnu"


def test_unknown_has_low_confidence_and_method(con):
    make_buildings(con, [("unk", None, None, None, None, None, square(55.14, 25.08, 0.0003))])
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    conf, method = con.execute("SELECT confidence, class_method FROM buildings").fetchone()
    assert conf < 0.5 and method == "none"


def test_photo_links_to_first_building_in_view(con):
    make_buildings(con, [
        ("near", None, None, 30.0, None, None, square(55.1402, 25.0799)),     # ~20 m à l'est
        ("far", None, None, 30.0, None, None, square(55.1408, 25.0799)),      # ~80 m à l'est
    ])
    con.execute("""CREATE TABLE photos (id VARCHAR, source VARCHAR, lon DOUBLE, lat DOUBLE,
                   compass_angle DOUBLE, captured_at VARCHAR, url VARCHAR, is_pano BOOLEAN)""")
    con.execute("INSERT INTO photos VALUES ('east','t',55.14,25.08,90,NULL,NULL,false)")
    con.execute("INSERT INTO photos VALUES ('west','t',55.14,25.08,270,NULL,NULL,false)")
    n = logic.link_photos(con, CRS, 120, 3)
    assert n == 1
    assert con.execute("SELECT photo_id, building_id FROM photo_building").fetchall() == [("east", "near")]


def test_landmark_enriches_name_and_height(con):
    make_buildings(con, [("b1", None, None, None, None, None, square(55.14, 25.08))])
    con.execute("""CREATE TABLE landmarks (qid VARCHAR, label VARCHAR, lon DOUBLE, lat DOUBLE,
                   height_m DOUBLE, image VARCHAR, type_label VARCHAR)""")
    con.execute("INSERT INTO landmarks VALUES ('Q1','Tour Test',55.1401,25.0801,300.0,NULL,NULL)")
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    assert logic.link_landmarks(con, CRS, 60) == 1
    name, h = con.execute("SELECT name, height FROM buildings").fetchone()
    assert name == "Tour Test" and h == 300.0


def test_landmarks_on_same_building_pick_one_deterministically(con):
    """Deux repères visent le même bâtiment : toujours le même résultat (avant 0.7.8, DuckDB en retenait un au hasard : 516 m ou 84 m)."""
    make_buildings(con, [("b1", None, None, None, 84.0, None, square(55.14, 25.08))])
    con.execute("""CREATE TABLE landmarks (qid VARCHAR, label VARCHAR, lon DOUBLE, lat DOUBLE,
                   height_m DOUBLE, image VARCHAR, type_label VARCHAR)""")
    con.execute("INSERT INTO landmarks VALUES ('Q2','Sans hauteur',55.14005,25.08005,NULL,NULL,NULL), ('Q1','Avec hauteur',55.1401,25.0801,516.0,NULL,NULL), "
                "('Q3','Autre hauteur',55.1402,25.0802,300.0,NULL,NULL)")
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    for _ in range(5):
        con.execute("UPDATE buildings SET height = 84.0, height_source = 'osm_overture'")
        logic.link_landmarks(con, CRS, 60)
        assert con.execute("SELECT height, height_source FROM buildings").fetchone() == (516.0, "wikidata")   # a une hauteur, puis le plus proche


def test_enrich_from_osm_fills_missing_attributes_and_ignores_yes(con):
    con.execute("""CREATE TABLE buildings (id VARCHAR, source VARCHAR, raw_class VARCHAR, raw_subtype VARCHAR,
                   height DOUBLE, num_floors INTEGER, name VARCHAR, geom GEOMETRY)""")
    con.execute("INSERT INTO buildings VALUES ('o1','overture',NULL,NULL,NULL,NULL,NULL, ST_GeomFromText(?))",
                [square(55.14, 25.08, 0.0003)])
    con.execute("INSERT INTO buildings VALUES ('o2','overture','house',NULL,6.0,NULL,NULL, ST_GeomFromText(?))",
                [square(55.15, 25.08, 0.0003)])
    con.execute("""CREATE TEMP TABLE osm_b (id VARCHAR, raw_class VARCHAR, name VARCHAR, height DOUBLE,
                   num_floors INTEGER, geom GEOMETRY)""")
    con.execute("INSERT INTO osm_b VALUES ('w1','apartments','Marina Tower',120.0,35, ST_GeomFromText(?))",
                [square(55.14, 25.08, 0.0003)])
    con.execute("INSERT INTO osm_b VALUES ('w2','yes','Ignore',99.0,9, ST_GeomFromText(?))",
                [square(55.15, 25.08, 0.0003)])
    assert logic.enrich_from_osm(con) == 2
    o1 = con.execute("SELECT raw_class, name, height, num_floors FROM buildings WHERE id='o1'").fetchone()
    assert o1 == ("apartments", "Marina Tower", 120.0, 35)
    o2 = con.execute("SELECT raw_class, height FROM buildings WHERE id='o2'").fetchone()
    assert o2 == ("house", 6.0)          # valeurs Overture conservées, 'yes' ignoré


def test_new_rules_floors_residential_amenity(con):
    big = square(55.14, 25.08, 0.0003)
    make_buildings(con, [
        ("mid", None, None, None, 12, None, big),                 # 12 étages -> immeuble indéterminé
        ("res_low", "residential", None, None, 2, None, big),     # residential, 2 étages -> villa
        ("res_any", "residential", None, None, None, None, big),  # residential sans étages
        ("resto", "restaurant", None, None, None, None, big),     # amenity -> commercial/public
        ("low", None, None, None, 2, None, big),                  # 2 étages, aire normale -> villa (faible confiance)
    ])
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    c = classes(con)
    assert c["mid"] == "immeuble_indetermine"
    assert c["res_low"] == "villa_maison"
    assert c["res_any"] == "residentiel_indetermine"
    assert c["resto"] == "commercial_public"
    assert c["low"] == "villa_maison"


def test_apply_human_labels_has_priority(con, tmp_path):
    make_buildings(con, [("a", None, None, 250.0, None, None, square(55.14, 25.08, 0.0003)),
                         ("b", None, None, None, None, None, square(55.15, 25.08, 0.0003))])
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    csv = tmp_path / "labels.csv"
    csv.write_text("building_id,human_class\na,commercial_public\nb,je_ne_sais_pas\nzzz,villa_maison\n", encoding="utf-8")
    assert logic.apply_human_labels(con, csv.as_posix()) == 1
    c = classes(con)
    assert c["a"] == "commercial_public" and c["b"] == "inconnu"
    assert con.execute("SELECT class_method, confidence FROM buildings WHERE id='a'").fetchone() == ("human", 1.0)


def test_floors_derived_labels_are_not_training_examples(con):
    big = square(55.14, 25.08, 0.0003)
    make_buildings(con, [
        ("res_low", "residential", None, None, 2, None, big),
        ("apts", "apartments", None, None, None, None, big),
        ("res_high", None, "residential", None, 8, None, big),
        ("house", "house", None, None, None, None, big),
    ])
    logic.add_area(con, CRS)
    logic.classify_buildings(con)
    m = dict(con.execute("SELECT id, class_method FROM buildings").fetchall())
    assert m["res_low"] == "floors_rule" and m["res_high"] == "floors_rule"
    assert m["apts"] == "overture_tag" and m["house"] == "overture_tag"
