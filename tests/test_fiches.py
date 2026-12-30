import importlib.util
import json
import os

import fiches
import mesh3d

HERE = os.path.dirname(os.path.abspath(__file__))


def _export():
    spec = importlib.util.spec_from_file_location("export3d_f", os.path.join(HERE, "..", "src", "14_export_3d.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _data():
    b = [{"id": "c", "name": "Burj Khalifa", "class": "tour", "height_m": 828.0, "height_source": "wikidata", "east_m": 0, "north_m": 0, "modele_3d": True},
         {"id": "a", "name": "Tour A", "class": "tour", "height_m": 150.5, "height_source": "dewa", "east_m": 600, "north_m": 0, "photo_id": "mly/42"},
         {"id": "n", "name": "", "class": "inconnu", "height_m": 200.0, "height_source": "gba", "east_m": 0, "north_m": 900},
         {"id": "loin", "name": "Loin", "class": "tour", "height_m": 300.0, "east_m": 1500, "north_m": 0},
         {"id": "bas", "name": "Bas", "class": "tour", "height_m": 50.0, "east_m": 10, "north_m": 0}]
    return {"center_lonlat": [55.2725, 25.195], "buildings": b}


def test_candidates_filter_sort_and_links():
    rows = fiches.candidates(_data())
    assert [r["id"] for r in rows] == ["n", "a"]                       # ni le modèle 3D, ni trop loin, ni trop bas
    assert "pKey=42" in rows[1]["lien_photo"] and rows[1]["hauteur_actuelle_m"] == "150,5"
    assert rows[0]["lien_recherche"] == "" and "lat=25.20" in rows[0]["lien_photo"]


def test_regeneration_keeps_typed_values_even_outside_radius(tmp_path):
    p = str(tmp_path / "f.csv")
    rows = fiches.merge([], fiches.candidates(_data()))
    rows[1]["hauteur_verifiee_m"] = "165,5"
    fiches.write_csv(p, rows)
    merged = fiches.merge(fiches.read_csv(p), fiches.candidates(_data(), radius=100))
    assert [r["id"] for r in merged] == ["a"] and merged[0]["hauteur_verifiee_m"] == "165,5"


def test_read_csv_accepts_excel_variants(tmp_path):
    p = tmp_path / "f.csv"
    p.write_bytes("id,nom,style,note\r\nx,T,pierre,hôtel\r\n".encode("cp1252"))
    assert fiches.read_csv(str(p))[0]["note"] == "hôtel"


def test_parse_reports_bad_values_and_defaults():
    f, warns = fiches.parse([{"id": "a", "classe": "tour", "hauteur_verifiee_m": "abc", "couleur_facade": "Doré"},
                             {"id": "b", "style": "igloo", "couleur_vitrage": "#112233"},
                             {"id": "c"}])
    assert f["a"]["style"] == "mur_rideau" and "height" not in f["a"] and f["b"]["style"] == "grille" and "c" not in f
    assert len(warns) == 2


def test_material_key_round_trip():
    k = fiches.material_key("pierre", fiches.rgb("sable"), fiches.rgb("bronze", True))
    st = fiches.style_of_key(k + ".001")
    assert len(k) < 60 and st["fixed"] and st["u0"] == 0.32 and abs(st["base"][0] - 0.55) < 0.003
    assert fiches.style_of_key("tour") is None
    assert mesh3d.key_color(k, "class") == st["base"]


def test_heights_and_separate_mesh_reach_the_glb(tmp_path):
    mod = _export()
    square = {"type": "Polygon", "coordinates": [[[55.27, 25.19], [55.2703, 25.19], [55.2703, 25.1903], [55.27, 25.1903], [55.27, 25.19]]]}
    rows = [("a", "tour", 100.0, "dewa", json.dumps(square), "A"), ("b", "tour", 100.0, "dewa", json.dumps(square), "B")]
    data, _ = fiches.parse([{"id": "a", "hauteur_verifiee_m": "180", "style": "bandeaux"}])
    rows = fiches.apply_heights(rows, data)
    meshes, m = mod.build_meshes(rows, 55.27, 25.19, 6.0, 3.0, 850.0, "class", fiche_keys=fiches.material_keys(data))
    key = [k for k in meshes if k.startswith("fiche~bandeaux")]
    assert len(key) == 1 and max(meshes[key[0]].v[2::3]) == 180 and max(meshes["tour"].v[2::3]) == 100
    assert m["height_sources"] == {"fiche": 1, "dewa": 1} and m["fiches_facade"] == 1
    p = str(tmp_path / "s.glb")
    mesh3d.write_glb(p, meshes)
    assert key[0] in [x["name"] for x in mesh3d.read_glb_header(p)[0]["materials"]]


def test_tower_on_low_podium_is_drawn():
    import parts
    mod = _export()

    def square(side):
        x, y = 55.27, 25.19
        return json.dumps({"type": "Polygon", "coordinates": [[[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]]})
    rows = [("a", "tour", 20.0, "dewa", square(.001), "A"), ("b", "tour", 100.0, "dewa", square(.001), "B")]
    by = {"a": (0.16, [("p", 188.0, None, square(.0004))]), "b": (0.16, [("q", 110.0, None, square(.0004))])}
    rows, podium = parts.raise_towers(rows, by)
    assert podium == {"a": 20.0} and rows[0][2] == 188.0 and rows[1][2] == 100.0      # b : écart trop faible
    meshes, m = mod.build_meshes(rows, 55.27, 25.19, 6.0, 3.0, 850.0, "class", parts_by=by, podium=podium)
    assert m["towers_on_podium"] == 1 and m["polygons"] == 3 and max(meshes["tour"].v[2::3]) == 188
    meshes, _ = mod.build_meshes([("a", "tour", 207.0, "fiche", square(.001), "A")], 55.27, 25.19, 6.0, 3.0, 850.0, "class", parts_by=by, podium=podium)
    assert max(meshes["tour"].v[2::3]) == 207


def test_large_blocks_get_their_own_facade():
    mod = _export()

    def square(side):
        x, y = 55.27, 25.19
        return json.dumps({"type": "Polygon", "coordinates": [[[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]]})
    rows = [("mall", "commercial_public", 24.0, "dewa", square(.001), "Mall"), ("tower", "tour", 200.0, "dewa", square(.0005), "T"),
            ("shed", "industriel", 12.0, "dewa", square(.001), "S")]
    meshes, m = mod.build_meshes(rows, 55.27, 25.19, 6.0, 3.0, 850.0, "class", style_blocks=True)
    assert m["blocks_styled"] == 1 and any(k.startswith("fiche~socle") for k in meshes) and "tour" in meshes and "industriel" in meshes
    assert fiches.block_key("x", "tour", 3000, 100) is None and fiches.block_key("x", "tour", 7000, 100)
