import json

import buildings_index as bi


INDEX = [{"name": "Time Place Tower", "height_m": 150.0, "height_source": "osm_overture", "east_m": 10.0, "north_m": 5.0, "radius_m": 20.0, "id": "t", "class": "tour"},
         {"name": "Marina 101", "height_m": 425.0, "height_source": "dewa", "east_m": 1.0, "north_m": 2.0, "radius_m": 40.0, "id": "m", "class": "inconnu"},
         {"name": "Marina Promenade", "height_m": 120.0, "height_source": "dewa", "east_m": 3.0, "north_m": 4.0, "radius_m": 30.0, "id": "p", "class": "tour"},
         {"name": "Élite Résidence", "height_m": 360.0, "height_source": "osm_overture", "east_m": 7.0, "north_m": 8.0, "radius_m": 30.0, "id": "e", "class": "tour"},
         {"name": "برج الماس", "height_m": 363.0, "height_source": "osm_overture", "east_m": 9.0, "north_m": 9.0, "radius_m": 30.0, "id": "d", "class": "tour"}]


def test_normalize_ignores_case_accents_and_punctuation():
    assert bi.normalize("  Élite   Résidence! ") == "elite residence"
    assert bi.normalize(None) == ""


def test_generic_words_do_not_block_the_match():
    assert [b["id"] for b in bi.search(INDEX, "time place dubai marina")] == ["t"]        # « dubai marina » omis des noms OSM
    assert [b["id"] for b in bi.search(INDEX, "Time Place")] == ["t"]


def test_accents_digits_and_arabic():
    assert [b["id"] for b in bi.search(INDEX, "elite residence")] == ["e"]
    assert [b["id"] for b in bi.search(INDEX, "Marina 101")] == ["m"]                        # « 101 » distinctif : pas Marina Promenade
    assert [b["id"] for b in bi.search(INDEX, "الماس")] == ["d"]


def test_tallest_first_and_no_match_and_generic_only_query():
    assert [b["id"] for b in bi.search(INDEX, "marina")][0] == "m"                           # requête 100 % générique : on garde tous les mots, tri par hauteur
    assert bi.search(INDEX, "burj khalifa") == [] and bi.search(INDEX, "") == []


def test_load_index_accepts_dict_or_list_and_missing_file(tmp_path):
    p = tmp_path / "i.json"
    p.write_text(json.dumps({"buildings": INDEX}), encoding="utf-8")
    assert len(bi.load_index(str(p))) == 5
    p.write_text(json.dumps(INDEX), encoding="utf-8")
    assert len(bi.load_index(str(p))) == 5 and bi.load_index(str(tmp_path / "absent.json")) == []
