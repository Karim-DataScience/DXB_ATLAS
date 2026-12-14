import importlib.util
import os
import sys
import types

import numpy as np

import test_surfaces as ts      # fausse API Blender (nœuds permissifs)

HERE = os.path.dirname(os.path.abspath(__file__))


def load(materials):
    bpy = types.ModuleType("bpy")
    bpy.data = types.SimpleNamespace(materials=materials)
    sys.modules["bpy"] = bpy
    spec = importlib.util.spec_from_file_location("haze_under_test", os.path.join(HERE, "..", "blender", "haze.py"))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop("bpy", None)
    return mod


def material_with_output(name, linked=True):
    mat, bsdf = ts.make_material(name)
    out = mat.node_tree.nodes.new("OUTPUT_MATERIAL")
    if linked:
        mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, bsdf, out


def test_horizon_color_is_the_median_of_the_band_around_the_equator():
    img = np.zeros((100, 200, 4), dtype=np.float32)
    img[:, :, :3] = (0.9, 0.9, 0.9)                              # haut et bas : clair
    img[48:52, :, :3] = (0.2, 0.25, 0.4)                          # bande d'horizon
    img[49, 10:15, :3] = (50.0, 50.0, 50.0)                       # un point très lumineux (soleil) ne doit pas fausser la médiane
    mod = load([])
    r, g, b = mod.horizon_color(img, band=0.03)
    assert (round(r, 3), round(g, 3), round(b, 3)) == (0.2, 0.25, 0.4)


def test_wrap_material_inserts_a_distance_mix_between_shader_and_output():
    mat, bsdf, out = material_with_output("tour")
    mod = load([mat])
    assert mod.apply(color=(0.2, 0.2, 0.3), near=800.0, far=5000.0) == (1, [])
    mix = out.inputs["Surface"].links[0].from_socket.node
    assert mix.kind == "ShaderNodeMixShader" and mix.inputs[1].links[0].from_socket.node is bsdf
    emit = mix.inputs[2].links[0].from_socket.node
    assert emit.kind == "ShaderNodeEmission" and emit.inputs["Color"].default_value[:3] == (0.2, 0.2, 0.3)
    rng = mix.inputs[0].links[0].from_socket.node
    assert (rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value) == (800.0, 5000.0)
    assert any(n.kind == "ShaderNodeCameraData" for n in mat.node_tree.nodes)


def test_materials_without_nodes_or_without_a_linked_surface_are_left_alone():
    plain = types.SimpleNamespace(name="x", node_tree=None)
    empty, _, out = material_with_output("y", linked=False)
    mod = load([plain, empty])
    assert mod.apply() == (0, []) and not out.inputs["Surface"].is_linked
