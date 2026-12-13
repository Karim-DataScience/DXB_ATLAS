import mesh3d
import scene_layers as sl

LON0, LAT0 = 55.1, 25.0


def sq(x=0.0, d=0.0003):
    a, b = LON0 + x, LON0 + x + d
    return ('{"type":"Polygon","coordinates":[[[%s,%s],[%s,%s],[%s,%s],[%s,%s],[%s,%s]]]}' % (a, LAT0, b, LAT0, b, LAT0 + d, a, LAT0 + d, a, LAT0))


def test_land_kind_maps_overture_subtypes_and_classes():
    assert sl.land_kind("sand", "beach") == "beach" and sl.land_kind("desert", None) == "beach" and sl.land_kind(None, "Dune") == "beach"
    assert sl.land_kind("park", "park") == "grass" and sl.land_kind("grass", None) == "grass" and sl.land_kind("recreation", "golf_course") == "grass"
    assert sl.land_kind("pedestrian", None) == "plaza" and sl.land_kind(None, "plaza") == "plaza"
    assert sl.land_kind("pedestrian", "park") == "plaza"                    # place prioritaire sur parc
    assert sl.land_kind("recreation", "pitch") == "grass" and sl.land_kind("forest", "wood") == "grass"
    assert sl.land_kind("recreation", "beach_resort") == "beach" and sl.land_kind("rock", "shingle") == "beach"
    assert sl.land_kind("residential", "residential") == "urban" and sl.land_kind("developed", "industrial") == "urban"
    assert sl.land_kind("construction", "construction") is None and sl.land_kind("tree", "tree") is None and sl.land_kind(None, None) is None


def test_land_layers_sit_between_ground_and_water_and_grass_covers_beach():
    assert sl.Z_GROUND < sl.Z_LAND["urban"] < sl.Z_LAND["beach"] < sl.Z_LAND["plaza"] < sl.Z_LAND["grass"] < sl.Z_WATER < sl.Z_PATH


def test_build_land_makes_one_mesh_per_kind_and_ignores_the_rest():
    meshes = {}
    feats = [("a", "sand", "beach", sq()), ("b", "park", "park", sq(0.001)), ("c", "pedestrian", None, sq(0.002)), ("d", "construction", None, sq(0.003)),
             ("e", "park", "garden", sq(0.004))]
    m = sl.build_land(meshes, feats, LON0, LAT0)
    assert set(meshes) == {"beach", "grass", "plaza"} and m["land_polygons"] == {"beach": 1, "grass": 2, "plaza": 1} and m["land_ignored"] == 1
    assert all(abs(z - sl.Z_LAND["grass"]) < 1e-9 for _, _, z in meshes["grass"].verts) if hasattr(meshes["grass"], "verts") else True
    assert m["land_triangulation_failures"] == 0 and mesh3d.LAYER_COLORS["grass"] != mesh3d.LAYER_COLORS["beach"]
