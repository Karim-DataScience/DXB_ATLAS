import importlib.util
import math
import os
import sys
import types

import pytest

import facade_math as fm

HERE = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ maths du motif
def test_along_wall_is_continuous_along_any_wall_and_constant_across_it():
    for ang in (0, 30, 90, 137, 250):
        nx, ny = math.cos(math.radians(ang)), math.sin(math.radians(ang))        # normale du mur
        dx, dy = -ny, nx                                                          # direction le long du mur
        x0, y0 = 12.0, -7.0
        assert fm.along_wall(nx, ny, x0 + 5 * dx, y0 + 5 * dy) - fm.along_wall(nx, ny, x0, y0) == pytest.approx(5.0)
        assert fm.along_wall(nx, ny, x0 + 9 * nx, y0 + 9 * ny) == pytest.approx(fm.along_wall(nx, ny, x0, y0))


def test_window_mask_is_periodic_per_bay_and_per_floor():
    assert fm.window_mask(0.5 * fm.BAY_W, 0.5 * fm.FLOOR_H) == 1.0                  # milieu de travée, milieu d'étage : vitre
    assert fm.window_mask(0.05 * fm.BAY_W, 0.5 * fm.FLOOR_H) == 0.0                 # bord de travée : trumeau
    assert fm.window_mask(0.5 * fm.BAY_W, 0.1 * fm.FLOOR_H) == 0.0                  # bas d'étage : allège
    assert fm.window_mask(0.5 * fm.BAY_W + 7 * fm.BAY_W, 0.5 * fm.FLOOR_H + 40 * fm.FLOOR_H) == 1.0


def test_roofs_get_no_windows_and_distance_fades_to_the_mean():
    assert fm.wall_factor(0.0) == 1.0 and fm.wall_factor(0.99) == 0.0 and fm.wall_factor(-1.0) == 0.0
    assert fm.far_blend(1.0, 0.0) == 1.0 and fm.far_blend(0.0, 0.0) == 0.0
    assert fm.far_blend(1.0, 5000.0) == pytest.approx(fm.MEAN_COVERAGE) and fm.far_blend(0.0, 5000.0) == pytest.approx(fm.MEAN_COVERAGE)
    mid = (fm.FADE_NEAR + fm.FADE_FAR) / 2
    assert fm.far_blend(1.0, mid) == pytest.approx(1.0 + (fm.MEAN_COVERAGE - 1.0) * 0.5)
    assert fm.far_blend(1.0, 300.0) == 1.0                                          # à 300 m le motif reste net (24 mm, 1080p : 1 pixel ~ 0,23 m)


def test_mean_coverage_matches_a_dense_sampling_of_a_wall():
    n, hit = 200, 0
    for i in range(n):
        for j in range(n):
            hit += fm.window_mask(i * fm.BAY_W / n, j * fm.FLOOR_H / n)
    assert hit / (n * n) == pytest.approx(fm.MEAN_COVERAGE, abs=0.01)


# ------------------------------------------------------------------ structure des nœuds avec une fausse API Blender
class Sock:
    def __init__(self, node, name, is_output):
        self.node, self.name, self.is_output, self.default_value, self.links = node, name, is_output, 0.0, []

    @property
    def is_linked(self):
        return bool(self.links)


class Socks(list):
    def __getitem__(self, k):
        return next(s for s in self if s.name == k) if isinstance(k, str) else super().__getitem__(k)


SPEC = {"ShaderNodeMath": (["A", "B", "C"], ["Value"]), "ShaderNodeNewGeometry": ([], ["Position", "Normal", "Tangent"]),
        "ShaderNodeSeparateXYZ": (["Vector"], ["X", "Y", "Z"]), "ShaderNodeCameraData": ([], ["View Vector", "View Z Depth", "View Distance"]),
        "ShaderNodeMix": (["Factor", "Factor_V", "A_F", "B_F", "A_V", "B_V", "A_C", "B_C"], ["R_F", "R_V", "R_C"]),
        "BSDF_PRINCIPLED": (["Base Color", "Roughness", "Metallic"], ["BSDF"])}


class Node:
    def __init__(self, kind):
        ins, outs = SPEC[kind]
        self.kind, self.type = kind, ("BSDF_PRINCIPLED" if kind == "BSDF_PRINCIPLED" else kind)
        self.inputs, self.outputs = Socks(Sock(self, n, False) for n in ins), Socks(Sock(self, n, True) for n in outs)
        self.operation = None
        self.data_type = None


class Tree:
    def __init__(self):
        self.nodes, self.links = self, self
        self.items, self.link_list = [], []

    def new(self, *args):                                       # nodes.new(kind) et links.new(out, in) partagent le nom : on distingue par l'argument
        if len(args) == 1:
            n = Node(args[0])
            self.items.append(n)
            return n
        out, inp = args
        assert out.is_output and not inp.is_output, "liens inversés"
        assert not inp.links, f"entrée « {inp.name} » déjà liée"
        inp.links.append(types.SimpleNamespace(from_socket=out))
        self.link_list.append((out, inp))

    def __iter__(self):
        return iter(self.items)


def load_facades(materials):
    bpy = types.ModuleType("bpy")
    bpy.data = types.SimpleNamespace(materials=materials)
    sys.modules["bpy"] = bpy
    spec = importlib.util.spec_from_file_location("facades_under_test", os.path.join(HERE, "..", "blender", "facades.py"))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop("bpy", None)                 # la fausse API ne doit pas fuir vers les autres tests
    return mod


def make_material(name):
    t = Tree()
    bsdf = t.new("BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.8, 0.2, 0.2, 1.0)
    return types.SimpleNamespace(name=name, node_tree=t), bsdf


def test_build_links_color_roughness_metallic_with_valid_operations():
    mat, bsdf = make_material("tour")
    mod = load_facades([mat])
    mod.build(mat.node_tree, bsdf, mod.style_for("tour"), palette="class")
    t = mat.node_tree
    assert bsdf.inputs["Base Color"].is_linked and bsdf.inputs["Roughness"].is_linked and bsdf.inputs["Metallic"].is_linked
    mix = bsdf.inputs["Base Color"].links[0].from_socket.node
    assert mix.kind == "ShaderNodeMix" and mix.data_type == "RGBA" and mix.inputs[6].default_value == (0.8, 0.2, 0.2, 1.0) and len(mix.inputs[7].default_value) == 4
    ops = {n.operation for n in t.items if n.kind == "ShaderNodeMath"}
    assert ops <= {"ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "FRACT", "GREATER_THAN", "LESS_THAN", "ABSOLUTE", "MINIMUM", "MAXIMUM", "MULTIPLY_ADD"} and "FRACT" in ops
    assert any(n.kind == "ShaderNodeCameraData" for n in t.items) and any(n.kind == "ShaderNodeNewGeometry" for n in t.items)


def test_styles_cover_every_class_and_realistic_palette_overrides_the_wall_color():
    mod = load_facades([])
    classes = ["tour", "immeuble_residentiel", "immeuble_indetermine", "residentiel_indetermine", "inconnu", "commercial_public", "villa_maison",
               "chantier", "annexe", "industriel", "religieux", "autre"]
    for c in classes:
        st = mod.style_for(c)
        assert 0.0 <= st["u0"] <= st["u1"] <= 1.0 and 0.0 <= st["z0"] <= st["z1"] <= 1.0 and st["bay"] > 0 and st["floor"] > 0
    assert mod.style_for("villa_maison.001") is mod.style_for("villa_maison") and mod.style_for("inconnu") is mod.style_for("immeuble_residentiel")
    assert mod.style_for("chantier")["u0"] == mod.style_for("chantier")["u1"]                         # chantier : béton sans fenêtres
    assert mod.style_for("tour")["u1"] - mod.style_for("tour")["u0"] > 0.8                           # mur-rideau : surtout du verre
    mat, bsdf = make_material("tour")
    mod.build(mat.node_tree, bsdf, mod.style_for("tour"), palette="realistic")
    mix = bsdf.inputs["Base Color"].links[0].from_socket.node
    assert mix.inputs[6].default_value == (*mod.style_for("tour")["base"], 1.0)                      # couleur de mur réaliste, pas la couleur de classe


def test_apply_skips_environment_materials_and_reports_failures():
    good, _ = make_material("tour")
    dup, _ = make_material("villa_maison.001")
    ground, _ = make_material("ground")
    broken = types.SimpleNamespace(name="annexe", node_tree=None)
    bad, bsdf_bad = make_material("autre")
    bsdf_bad.inputs["Roughness"].links.append(object())                             # entrée déjà liée -> la construction échoue sur ce matériau
    mod = load_facades([good, dup, ground, broken, bad])
    ok, ko = mod.apply()
    assert ok == ["tour", "villa_maison.001"] and [m for m, _ in ko] == ["autre"]
    assert not [n for n in ground.node_tree.items if n.kind == "ShaderNodeMath"]    # sol : intact
