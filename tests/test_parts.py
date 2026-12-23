import importlib.util
import os

import mesh3d
import parts

HERE = os.path.dirname(os.path.abspath(__file__))
LON0, LAT0 = 55.1, 25.0


def _export():
    spec = importlib.util.spec_from_file_location("export3d", os.path.join(HERE, "..", "src", "14_export_3d.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sq(d=0.0003, x=0.0):
    a, b = LON0 + x, LON0 + x + d
    return ('{"type":"Polygon","coordinates":[[[%s,%s],[%s,%s],[%s,%s],[%s,%s],[%s,%s]]]}'
            % (a, LAT0, b, LAT0, b, LAT0 + d, a, LAT0 + d, a, LAT0))


def run(parts_by, hv=150.0):
    ex = _export()
    rows = [("b1", "tour", hv, "osm_overture", sq(), "Tour")]
    return ex.build_meshes(rows, LON0, LAT0, 6.0, 3.0, 600.0, "class", (), parts_by)


PODIUM_TOWER = [("p1", 20.0, None, sq()), ("p2", 150.0, 20.0, sq(0.0002))]


def test_extrude_base_lifts_walls():
    v, t, ok = mesh3d.extrude([(0, 0), (10, 0), (10, 10), (0, 10)], [], 50.0, 20.0)
    assert ok and min(p[2] for p in v) == 20.0 and max(p[2] for p in v) == 50.0
    v0, _, _ = mesh3d.extrude([(0, 0), (10, 0), (10, 10), (0, 10)], [], 50.0)
    assert min(p[2] for p in v0) == 0.0                                     # comportement historique inchangé


def test_prepare_skips_parts_without_height_or_too_thin():
    rows = [("a", None, None, sq()), ("b", 0, None, sq()), ("c", 20.5, 20.0, sq()), ("d", 30.0, 10.0, sq())]
    out = parts.prepare(rows, LON0, LAT0)
    assert len(out) == 1 and (out[0][2], out[0][3]) == (10.0, 30.0)


def test_select_rules():
    prep = parts.prepare(PODIUM_TOWER, LON0, LAT0)
    assert parts.select(prep, 150.0, True, 0.95)[1] == "ok"
    assert parts.select(prep, 150.0, True, 0.3) == (None, "couverture")
    assert parts.select(prep, 150.0, True, None) == (None, "couverture")
    assert parts.select(prep, 300.0, True, 0.95) == (None, "hauteur_incoherente")
    assert parts.select(prep, 300.0, False, 0.95)[1] == "ok"                 # hauteur du bâtiment = valeur par défaut : pas de comparaison
    assert parts.select([], 150.0, True, 1.0) == (None, "sans_hauteur")


def test_build_meshes_uses_parts_and_keeps_baseline_without():
    _, base = run(None)
    _, m = run({"b1": (0.95, PODIUM_TOWER)})
    assert m["buildings_with_parts"] == 1 and m["parts_drawn"] == 2
    assert m["triangles"] > base["triangles"] and m["max_height_m"] == 150.0
    assert base["buildings_with_parts"] == 0 and base["parts_drawn"] == 0


def test_build_meshes_rejects_incoherent_parts():
    _, base = run(None)
    _, m = run({"b1": (0.4, PODIUM_TOWER)})
    assert m["buildings_with_parts"] == 0 and m["parts_rejected"]["couverture"] == 1
    assert m["triangles"] == base["triangles"]                               # repli LoD1 : maillage identique


def test_tall_construction_sites_are_drawn_as_finished_towers_when_asked():
    ex = _export()
    rows = [("c1", "chantier", 200.0, "osm_overture", sq(), "Grand chantier"), ("c2", "chantier", 30.0, "osm_overture", sq(0.001), "Petit chantier")]
    meshes, m = ex.build_meshes(rows, LON0, LAT0, 6.0, 3.0, 600.0, "class", (), None, (), 100.0)
    assert set(meshes) == {"tour", "chantier"} and m["chantier_as_tower"] == 1
    meshes0, m0 = ex.build_meshes(rows, LON0, LAT0, 6.0, 3.0, 600.0, "class", (), None, (), None)
    assert set(meshes0) == {"chantier"} and "chantier_as_tower" not in m0


def test_spire_is_narrow_and_high():
    def square(s):
        return [(0, 0), (s, 0), (s, s), (0, s)]

    assert parts.is_spire(square(1.1), 828.0) and parts.is_spire(square(4.5), 760.0)
    assert not parts.is_spire(square(12.0), 700.0) and not parts.is_spire(square(3.0), 20.0)
