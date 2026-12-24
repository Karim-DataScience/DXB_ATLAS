"""Façades procédurales pour Blender : fenêtres alignées par étage, pilotées par la hauteur (altitude Z), sur les matériaux de bâtiments importés du GLB.

Reproduit en nœuds les formules de src/facade_math.py (testées hors Blender) : coordonnée le long du mur u = nx*y - ny*x ; étage et travée selon le style de la classe (STYLES) ;
les toits (normale verticale) restent unis ; au-delà de 500 m le motif se fond dans sa moyenne (anti-moiré). Verre : sombre, peu rugueux, un peu métallique.

NON TESTÉ dans Blender 5.1 (structure testée avec une fausse API dans tests/test_facades_stub.py). En cas d'erreur sur un matériau, il est laissé tel quel et
signalé ; `--no-facades` désactive tout.
"""
import bpy

import facade_math as fm

SKIP = {"ground", "water", "road", "path", "tree", "trunk", "fleche", "beach", "plaza", "grass", "urban"}

# Style par classe de bâtiment. `base` = couleur du mur (palette « realistic ») ; `glass` = vitrage ; bay = travée (m) ; floor = étage (m) ;
# u0/u1, z0/z1 = part de la travée / de l'étage occupée par la vitre (u0 = u1 : pas de fenêtres). Valeurs de départ à ajuster à l'œil, pas des mesures.
STYLES = {
    "tour": dict(base=(0.60, 0.65, 0.70), glass=(0.02, 0.06, 0.09), bay=1.8, floor=3.6, u0=0.04, u1=0.96, z0=0.18, z1=0.84),      # mur-rideau
    "immeuble": dict(base=(0.80, 0.76, 0.68), glass=(0.05, 0.09, 0.12), bay=3.2, floor=3.3, u0=0.20, u1=0.80, z0=0.30, z1=0.78),
    "commercial_public": dict(base=(0.70, 0.72, 0.74), glass=(0.04, 0.08, 0.11), bay=2.4, floor=4.0, u0=0.10, u1=0.90, z0=0.20, z1=0.80),
    "villa_maison": dict(base=(0.88, 0.83, 0.74), glass=(0.08, 0.10, 0.12), bay=4.0, floor=3.0, u0=0.30, u1=0.70, z0=0.30, z1=0.75),
    "chantier": dict(base=(0.60, 0.60, 0.58), glass=(0.05, 0.07, 0.09), bay=3.2, floor=3.5, u0=0.5, u1=0.5, z0=0.3, z1=0.7),         # béton nu, sans fenêtres
    "autre": dict(base=(0.78, 0.75, 0.70), glass=(0.06, 0.09, 0.12), bay=3.5, floor=3.5, u0=0.30, u1=0.70, z0=0.30, z1=0.70),
}
ALIASES = {"contexte": "autre", "immeuble_residentiel": "immeuble", "immeuble_indetermine": "immeuble", "residentiel_indetermine": "immeuble", "inconnu": "immeuble",
           "annexe": "autre", "industriel": "autre", "religieux": "autre"}


def style_for(name):
    base = name.split(".")[0]
    return STYLES[ALIASES.get(base, base)] if ALIASES.get(base, base) in STYLES else STYLES["immeuble"]


def _math(nt, op, *args):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, a in enumerate(args):
        if hasattr(a, "node"):                       # socket de sortie d'un autre nœud
            nt.links.new(a, n.inputs[i])
        else:
            n.inputs[i].default_value = float(a)
    return n.outputs[0]


def build(nt, bsdf, style, palette="realistic", gloss=False):
    floor_h, bay_w, u0, u1, z0, z1 = style["floor"], style["bay"], style["u0"], style["u1"], style["z0"], style["z1"]
    mean_cov = max((u1 - u0) * (z1 - z0), 0.0)
    glass = (*style["glass"], 1.0)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sp, sn = nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sp.inputs[0])
    nt.links.new(geo.outputs["Normal"], sn.inputs[0])
    px, py, pz = sp.outputs[0], sp.outputs[1], sp.outputs[2]
    nx, ny, nz = sn.outputs[0], sn.outputs[1], sn.outputs[2]
    u = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", nx, py), _math(nt, "MULTIPLY", ny, px))        # u = nx*y - ny*x
    fu = _math(nt, "FRACT", _math(nt, "DIVIDE", u, bay_w))
    fz = _math(nt, "FRACT", _math(nt, "DIVIDE", pz, floor_h))
    in_u = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", fu, u0), _math(nt, "LESS_THAN", fu, u1))
    in_z = _math(nt, "MULTIPLY", _math(nt, "GREATER_THAN", fz, z0), _math(nt, "LESS_THAN", fz, z1))
    wall = _math(nt, "LESS_THAN", _math(nt, "ABSOLUTE", nz), 0.5)
    mask = _math(nt, "MULTIPLY", _math(nt, "MULTIPLY", in_u, in_z), wall)
    cam = nt.nodes.new("ShaderNodeCameraData")
    f = _math(nt, "MINIMUM", _math(nt, "MAXIMUM", _math(nt, "DIVIDE", _math(nt, "SUBTRACT", cam.outputs["View Z Depth"], fm.FADE_NEAR),
                                                       fm.FADE_FAR - fm.FADE_NEAR), 0.0), 1.0)
    cov = _math(nt, "ADD", mask, _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", mean_cov, mask), f))   # mask + (moyenne - mask) * f
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(cov, mix.inputs[0])
    base = bsdf.inputs["Base Color"]
    if palette == "realistic":
        mix.inputs[6].default_value = (*style["base"], 1.0)
    elif base.is_linked:
        nt.links.new(base.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = tuple(base.default_value)
    mix.inputs[7].default_value = glass
    nt.links.new(mix.outputs[2], base)
    # gloss=False (sans HDRI) : verre mat, sinon le ciel uni reflété dessine une bande d'horizon (0.7.4).
    # gloss=True (avec --hdri) : verre brillant, les vrais reflets du ciel HDRI le rendent crédible.
    r_k, m_k, spec = (-0.62, 0.5, 0.5) if gloss else (-0.25, 0.1, 0.2)
    nt.links.new(_math(nt, "MULTIPLY_ADD", cov, r_k, 0.7), bsdf.inputs["Roughness"])
    nt.links.new(_math(nt, "MULTIPLY", cov, m_k), bsdf.inputs["Metallic"])
    for name in ("Specular IOR Level", "Specular"):          # nom selon la version de Blender
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = spec
            break


def apply(palette="realistic", gloss=False):
    """Applique les façades à tous les matériaux de bâtiments. Retourne (réussis, [(matériau, erreur)])."""
    ok, ko = [], []
    for mat in list(bpy.data.materials):
        if mat.name.split(".")[0] in SKIP or getattr(mat, "node_tree", None) is None:
            continue
        try:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            build(mat.node_tree, bsdf, style_for(mat.name), palette, gloss)
            ok.append(mat.name)
        except Exception as e:                       # noqa: BLE001
            ko.append((mat.name, repr(e)))
    return ok, ko
