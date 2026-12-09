"""Façades procédurales pour Blender : fenêtres alignées par étage, pilotées par la hauteur (altitude Z), sur les matériaux de bâtiments importés du GLB.

Reproduit en nœuds les formules de src/facade_math.py (testées hors Blender) : coordonnée le long du mur u = nx*y - ny*x, étage = Z / 3,5 m, travée = 3,2 m ;
les toits (normale verticale) restent unis ; au-delà de 150 m le motif se fond dans sa moyenne (anti-moiré). Verre : sombre, peu rugueux, un peu métallique.

NON TESTÉ dans Blender 5.1 (structure testée avec une fausse API dans tests/test_facades_stub.py). En cas d'erreur sur un matériau, il est laissé tel quel et
signalé ; `--no-facades` désactive tout.
"""
import bpy

import facade_math as fm

SKIP = {"ground", "water", "road", "path", "tree", "trunk"}


def _math(nt, op, *args):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, a in enumerate(args):
        if hasattr(a, "node"):                       # socket de sortie d'un autre nœud
            nt.links.new(a, n.inputs[i])
        else:
            n.inputs[i].default_value = float(a)
    return n.outputs[0]


def build(nt, bsdf, floor_h=fm.FLOOR_H, bay_w=fm.BAY_W, glass=(0.035, 0.07, 0.11, 1.0)):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sp, sn = nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sp.inputs[0])
    nt.links.new(geo.outputs["Normal"], sn.inputs[0])
    px, py, pz = sp.outputs[0], sp.outputs[1], sp.outputs[2]
    nx, ny, nz = sn.outputs[0], sn.outputs[1], sn.outputs[2]
    u = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", nx, py), _math(nt, "MULTIPLY", ny, px))        # u = nx*y - ny*x
    fu = _math(nt, "FRACT", _math(nt, "DIVIDE", u, bay_w))
    fz = _math(nt, "FRACT", _math(nt, "DIVIDE", pz, floor_h))
    in_u = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", fu, fm.U0), _math(nt, "LESS_THAN", fu, fm.U1))
    in_z = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", fz, fm.Z0), _math(nt, "LESS_THAN", fz, fm.Z1))
    wall = _math(nt, "LESS_THAN", _math(nt, "ABSOLUTE", nz), 0.5)
    mask = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", in_u, in_z), wall)
    cam = nt.nodes.new("ShaderNodeCameraData")
    f = _math(nt, "MINIMUM", _math(nt, "MAXIMUM", _math(nt, "DIVIDE", _math(nt, "SUBTRACT", cam.outputs["View Z Depth"], fm.FADE_NEAR),
                                                       fm.FADE_FAR - fm.FADE_NEAR), 0.0), 1.0)
    cov = _math(nt, "ADD", mask, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", fm.MEAN_COVERAGE, mask), f))   # mask + (moyenne - mask) * f
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(cov, mix.inputs[0])
    base = bsdf.inputs["Base Color"]
    if base.is_linked:
        nt.links.new(base.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = tuple(base.default_value)
    mix.inputs[7].default_value = glass
    nt.links.new(mix.outputs[2], base)
    nt.links.new(_math(nt, "MULTIPLY_ADD", cov, -0.62, 0.7), bsdf.inputs["Roughness"])
    nt.links.new(_math(nt, "MULTIPLY", cov, 0.5), bsdf.inputs["Metallic"])


def apply(floor_h=fm.FLOOR_H, bay_w=fm.BAY_W):
    """Applique les façades à tous les matériaux de bâtiments. Retourne (réussis, [(matériau, erreur)])."""
    ok, ko = [], []
    for mat in list(bpy.data.materials):
        if mat.name.split(".")[0] in SKIP or getattr(mat, "node_tree", None) is None:
            continue
        try:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            build(mat.node_tree, bsdf, floor_h, bay_w)
            ok.append(mat.name)
        except Exception as e:                       # noqa: BLE001
            ko.append((mat.name, repr(e)))
    return ok, ko
