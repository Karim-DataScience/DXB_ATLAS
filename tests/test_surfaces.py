import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))


class Sock:
    def __init__(self, node, name, is_output):
        self.node, self.name, self.is_output, self.default_value, self.links = node, name, is_output, 0.0, []

    @property
    def is_linked(self):
        return bool(self.links)


class Socks(dict):
    def __init__(self, node, is_output):
        super().__init__()
        self.node, self.is_output = node, is_output

    def __getitem__(self, k):                                   # fausse API permissive : tout nom de prise existe
        if k not in self:
            self[k] = Sock(self.node, k, self.is_output)
        return super().__getitem__(k)


class Node:
    def __init__(self, kind):
        self.kind = kind
        self.type = "BSDF_PRINCIPLED" if kind == "BSDF_PRINCIPLED" else kind
        self.inputs, self.outputs = Socks(self, False), Socks(self, True)
        self.operation = self.data_type = None


class Links(list):
    def new(self, out, inp):
        assert out.is_output and not inp.is_output
        assert not inp.links, f"entrée « {inp.name} » déjà liée"
        inp.links.append(types.SimpleNamespace(from_socket=out, to_socket=inp))
        self.append((out, inp))

    def remove(self, link):
        link.to_socket.links.remove(link)


class Nodes(list):
    def new(self, kind):
        n = Node(kind)
        self.append(n)
        return n


class Tree:
    def __init__(self):
        self.nodes, self.links = Nodes(), Links()


def make_material(name, linked_color=False):
    t = Tree()
    bsdf = t.nodes.new("BSDF_PRINCIPLED")
    if linked_color:
        t.links.new(Sock(None, "src", True), bsdf.inputs["Base Color"])
    return types.SimpleNamespace(name=name, node_tree=t), bsdf


def load(materials):
    bpy = types.ModuleType("bpy")
    bpy.data = types.SimpleNamespace(materials=materials)
    sys.modules["bpy"] = bpy
    spec = importlib.util.spec_from_file_location("surfaces_under_test", os.path.join(HERE, "..", "blender", "surfaces.py"))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop("bpy", None)
    return mod


def test_land_materials_get_noise_colour_roughness_and_bump():
    mat, bsdf = make_material("road", linked_color=True)                  # couleur importée du GLB : doit être remplacée
    mod = load([mat])
    ok, ko = mod.apply()
    assert ok == ["road"] and not ko
    kinds = [n.kind for n in mat.node_tree.nodes]
    assert kinds.count("ShaderNodeTexNoise") == 2 and "ShaderNodeBump" in kinds and "ShaderNodeMix" in kinds
    assert bsdf.inputs["Base Color"].links[0].from_socket.node.kind == "ShaderNodeMix"
    assert bsdf.inputs["Roughness"].default_value == mod.RECIPES["road"]["rough"]
    assert bsdf.inputs["Normal"].is_linked


def test_water_is_matte_without_hdri_and_glossy_with_it():
    for gloss, key in ((False, "rough_matte"), (True, "rough_gloss")):
        mat, bsdf = make_material("water")
        mod = load([mat])
        assert mod.apply(gloss=gloss)[0] == ["water"]
        assert bsdf.inputs["Roughness"].default_value == mod.WATER[key]
        assert bsdf.inputs["Normal"].is_linked


def test_apply_ignores_buildings_and_reports_failures():
    tower, _ = make_material("tour")
    tree2, _ = make_material("tree.001")
    broken = types.SimpleNamespace(name="ground", node_tree=None)
    bad, bsdf_bad = make_material("trunk")
    bsdf_bad.inputs["Normal"].links.append(object())                          # entrée déjà liée -> échec sur ce matériau seulement
    mod = load([tower, tree2, broken, bad])
    ok, ko = mod.apply()
    assert ok == ["tree.001"] and [m for m, _ in ko] == ["trunk"]
    assert not tower.node_tree.nodes[1:]                                       # bâtiment : intact


def test_textures_replace_noise_when_color_map_exists_and_fall_back_otherwise(tmp_path):
    (tmp_path / "road").mkdir()
    (tmp_path / "road" / "color.jpg").write_bytes(b"x")
    (tmp_path / "road" / "normal.png").write_bytes(b"x")
    (tmp_path / "road" / "tile_m.txt").write_text("4,0")
    mat, bsdf = make_material("road")
    other, bsdf2 = make_material("ground")                                  # pas de dossier ground : bruit
    mod = load([mat, other])
    mod.bpy.data.images = types.SimpleNamespace(load=lambda f: types.SimpleNamespace(filepath=f, colorspace_settings=types.SimpleNamespace(name="")))
    ok, ko = mod.apply(texture_dir=str(tmp_path))
    assert ok == ["road", "ground"] and not ko
    kinds = [n.kind for n in mat.node_tree.nodes]
    assert kinds.count("ShaderNodeTexImage") == 2 and "ShaderNodeNormalMap" in kinds and "ShaderNodeTexNoise" not in kinds      # color + normal, pas de roughness
    imgs = [n.image for n in mat.node_tree.nodes if n.kind == "ShaderNodeTexImage"]
    assert {i.colorspace_settings.name for i in imgs} == {"sRGB", "Non-Color"}
    assert [n for n in mat.node_tree.nodes if n.kind == "ShaderNodeMapping"][0].inputs["Scale"].default_value == (0.25, 0.25, 0.25)
    assert [n.kind for n in other.node_tree.nodes].count("ShaderNodeTexNoise") == 2


def test_texture_tone_desaturates_asphalt_by_default_and_reads_tone_txt(tmp_path):
    for layer in ("road", "ground"):
        (tmp_path / layer).mkdir()
        (tmp_path / layer / "color.jpg").write_bytes(b"x")
    (tmp_path / "ground" / "tone.txt").write_text("0,5 0.8")
    road, b_road = make_material("road")
    ground, b_ground = make_material("ground")
    mod = load([road, ground])
    mod.bpy.data.images = types.SimpleNamespace(load=lambda f: types.SimpleNamespace(filepath=f, colorspace_settings=types.SimpleNamespace(name="")))
    assert mod.apply(texture_dir=str(tmp_path))[0] == ["road", "ground"]
    hs_road = b_road.inputs["Base Color"].links[0].from_socket.node
    hs_ground = b_ground.inputs["Base Color"].links[0].from_socket.node
    assert hs_road.kind == "ShaderNodeHueSaturation" and hs_road.inputs["Saturation"].default_value == 0.35
    assert (hs_ground.inputs["Saturation"].default_value, hs_ground.inputs["Value"].default_value) == (0.5, 0.8)


def test_land_zone_materials_reuse_ground_and_path_textures_and_grass_falls_back_to_noise(tmp_path):
    for layer in ("ground", "path"):
        (tmp_path / layer).mkdir()
        (tmp_path / layer / "color.jpg").write_bytes(b"x")
    beach, _ = make_material("beach")
    plaza, _ = make_material("plaza.001")
    grass, _ = make_material("grass")
    mod = load([beach, plaza, grass])
    mod.bpy.data.images = types.SimpleNamespace(load=lambda f: types.SimpleNamespace(filepath=f, colorspace_settings=types.SimpleNamespace(name="")))
    ok, ko = mod.apply(texture_dir=str(tmp_path))
    assert ok == ["beach", "plaza.001", "grass"] and not ko
    kinds = lambda m: [n.kind for n in m.node_tree.nodes]                        # noqa: E731
    assert "ShaderNodeTexImage" in kinds(beach) and "ShaderNodeTexImage" in kinds(plaza) and "ShaderNodeTexImage" not in kinds(grass)
    assert kinds(grass).count("ShaderNodeTexNoise") == 2




class _Elements(list):
    def new(self, pos):
        e = types.SimpleNamespace(position=pos, color=None)
        self.append(e)
        return e


def _water_with_ramp_support():
    mat, bsdf = make_material("water")
    nodes = mat.node_tree.nodes
    orig = nodes.new

    def new(kind):
        n = orig(kind)
        if kind == "ShaderNodeValToRGB":
            n.color_ramp = types.SimpleNamespace(elements=_Elements([types.SimpleNamespace(position=0.0, color=None), types.SimpleNamespace(position=1.0, color=None)]))
        return n
    nodes.new = new
    return mat, bsdf


def test_water_without_shore_map_keeps_the_old_look_and_with_it_adds_the_depth_ramp(tmp_path):
    mod = load([])
    mat, bsdf = _water_with_ramp_support()
    mod.build_water(mat.node_tree, bsdf, False)
    kinds = [n.kind for n in mat.node_tree.nodes]
    assert "ShaderNodeTexImage" not in kinds and "ShaderNodeValToRGB" not in kinds
    assert not bsdf.inputs["Base Color"].links                          # couleur unie conservée

    mod.bpy.data.images = types.SimpleNamespace(load=lambda p: types.SimpleNamespace(path=p, colorspace_settings=types.SimpleNamespace(name="sRGB")))
    mat, bsdf = _water_with_ramp_support()
    shore = {"x0": -3000.0, "y0": -3000.0, "res_m": 4.0, "w": 1500, "h": 1500, "dmax_m": 250.0, "png_path": str(tmp_path / "s.png")}
    mod.build_water(mat.node_tree, bsdf, True, shore=shore, animate=True)    # animate : l'absence de pilotes dans la fausse API ne doit rien casser
    nodes = mat.node_tree.nodes
    tex = next(n for n in nodes if n.kind == "ShaderNodeTexImage")
    ramp = next(n for n in nodes if n.kind == "ShaderNodeValToRGB")
    assert tex.extension == "EXTEND" and tex.interpolation == "Linear" and tex.image.colorspace_settings.name == "Non-Color"
    assert [round(e.position, 2) for e in ramp.color_ramp.elements] == [p for p, _ in mod.WATER_RAMP]
    assert ramp.color_ramp.elements[0].color[:3] == mod.WATER_RAMP[0][1] and ramp.color_ramp.elements[-1].color[:3] == mod.WATER_RAMP[-1][1]
    assert bsdf.inputs["Base Color"].links[0].from_socket.node is ramp
    divs = sorted(n.inputs[1].default_value for n in nodes if n.kind == "ShaderNodeMath" and n.operation == "DIVIDE")
    assert divs == [6000.0, 6000.0]                                      # largeur de la carte en mètres : 1500 pixels x 4 m


def test_water_ramp_goes_from_light_turquoise_at_the_shore_to_dark_blue_offshore():
    mod = load([])
    near, far = mod.WATER_RAMP[0][1], mod.WATER_RAMP[-1][1]
    assert near[1] > far[1] and near[2] > far[2] and sum(near) > 2 * sum(far)
    assert [p for p, _ in mod.WATER_RAMP] == sorted(p for p, _ in mod.WATER_RAMP)
