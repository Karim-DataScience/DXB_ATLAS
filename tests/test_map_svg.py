import xml.dom.minidom

import map_svg as ms


def sq(x, y, d=50.0):
    return [(x, y), (x + d, y), (x + d, y + d), (x, y + d)]


def test_svg_is_well_formed_and_draws_water_grid_buildings_path_and_waypoints():
    blds = [{"name": "Tour A & Co", "height": 300.0, "rings": [sq(0, 0)]}, {"name": "Basse", "height": 20.0, "rings": [sq(200, 200)]}]
    svg = ms.svg_map(blds, [sq(-100, -100, 600)], path=[(0.0, 0.0, 50.0), (250.0, 250.0, 50.0)], hits=["Tour A & Co"], waypoints=[(0.0, 0.0, 50.0), (250.0, 250.0, 60.0)], size=800)
    doc = xml.dom.minidom.parseString(svg)                                          # XML valide (« & » échappé)
    assert doc.documentElement.tagName == "svg" and "Tour A &amp; Co 300 m" in svg
    assert svg.count("<polygon") == 3 and "<polyline" in svg and 'stroke="#d22"' in svg and "E 0" in svg and "N 0" in svg
    assert "Basse" not in svg                                                       # bâtiment bas non étiqueté
    assert "1 (0, 0) @50 m" in svg and "2 (250, 250) @60 m" in svg


def test_svg_north_is_up_and_free_path_is_green():
    svg = ms.svg_map([{"name": None, "height": 10.0, "rings": [sq(0, 0, 100)]}], [], path=[(0.0, 0.0, 10.0), (0.0, 100.0, 10.0)], size=100)
    assert 'points="0.0,100.0 0.0,0.0"' in svg and 'stroke="#1a8"' in svg            # nord (y=100) en haut (y SVG = 0)
    try:
        ms.svg_map([], [])
    except ValueError:
        pass
    else:
        raise AssertionError
