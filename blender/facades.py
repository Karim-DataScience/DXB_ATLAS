"""Façades procédurales pour Blender : fenêtres alignées par étage, pilotées par la hauteur (altitude Z), sur les matériaux de bâtiments importés du GLB.

Reproduit en nœuds les formules de src/facade_math.py (testées hors Blender) : coordonnée le long du mur u = nx*y - ny*x ; étage et travée selon le style de la classe (STYLES) ;
les toits (normale verticale) restent unis ; au-delà de 500 m le motif se fond dans sa moyenne (anti-moiré). Verre : sombre, peu rugueux, un peu métallique.

NON TESTÉ dans Blender 5.1 (structure testée avec une fausse API dans tests/test_facades_stub.py). En cas d'erreur sur un matériau, il est laissé tel quel et
signalé ; `--no-facades` désactive tout.
"""
import os

import bpy

import facade_math as fm
import fiches
import photo_textures

SKIP = {"ground", "water", "road", "path", "tree", "trunk", "fleche", "toiture", "beach", "plaza", "grass", "urban"}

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
    custom = fiches.style_of_key(name)
    if custom:
        return custom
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


# Variations par bâtiment (--no-variation pour les couper). Teintes plausibles choisies à l'œil, pas relevées.
WALL_TINTS = ((1.0, 1.0, 1.0), (1.02, 0.96, 0.86), (0.90, 0.80, 0.66), (0.78, 0.79, 0.81), (0.88, 0.72, 0.60))   # multiplient la couleur du style
GLASS_TINTS = ((0.02, 0.06, 0.09), (0.03, 0.09, 0.08), (0.09, 0.07, 0.04), (0.10, 0.12, 0.14), (0.02, 0.03, 0.05))  # tours : bleu, vert, bronze, argent, sombre
ROOF_COLORS = ((0.30, 0.29, 0.27), (0.45, 0.42, 0.37), (0.20, 0.20, 0.21), (0.55, 0.52, 0.47))
BLIND = (0.15, 0.15, 0.14)          # fenêtre avec store ou rideau clair
BLIND_SHARE = 0.11
# Toiture des grands blocs : zones d'étanchéité ROOF_ZONE (m) peu contrastées, semées d'édicules de ROOF_UNIT m. Décor inventé.
ROOF_ZONE, ROOF_UNIT, ROOF_UNIT_SHARE = (26.0, 17.0), 4.0, 0.07
ROOFSCAPE = ((0.34, 0.31, 0.26),) * 4 + ((0.30, 0.28, 0.24),) * 3 + ((0.24, 0.23, 0.21),)
GEAR_NEAR, GEAR_FAR = 250.0, 800.0     # m : les blocs techniques s'effacent avant les fenêtres (mouchetis vu de haut)


def _mix(nt, fac, a, b):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    for i, v in ((0, fac), (6, a), (7, b)):
        if hasattr(v, "node"):
            nt.links.new(v, n.inputs[i])
        else:
            n.inputs[i].default_value = float(v) if i == 0 else (*v, 1.0)
    return n.outputs[2]


def _pick(nt, t, colors):
    """Couleur choisie dans `colors` selon t dans [0, 1[."""
    out = colors[0]
    for i, c in enumerate(colors[1:], 1):
        out = _mix(nt, _math(nt, "GREATER_THAN", t, i / len(colors)), out, c)
    return out


def _noise(nt, x, y):
    """Bruit blanc [0, 1] constant par case entière (x, y)."""
    v = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "FLOOR", x), v.inputs[0])
    nt.links.new(_math(nt, "FLOOR", y), v.inputs[1])
    n = nt.nodes.new("ShaderNodeTexWhiteNoise")
    n.noise_dimensions = "2D"
    nt.links.new(v.outputs[0], n.inputs["Vector"])
    return n.outputs["Value"]


def build(nt, bsdf, style, palette="realistic", gloss=False, vary=False):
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
    color = mix.outputs[2]
    if vary and palette == "realistic":
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "bati"                  # posé par tag_buildings()
        t = at.outputs["Fac"]
        wall_color = _pick(nt, t, [tuple(min(a * b, 1.0) for a, b in zip(style["base"], k)) for k in WALL_TINTS])
        if not style.get("fixed"):                  # couleurs saisies dans une fiche : jamais teintées au hasard
            nt.links.new(wall_color, mix.inputs[6])
        t2 = _math(nt, "FRACT", _math(nt, "MULTIPLY", t, 7.31))
        pane = _pick(nt, t2, GLASS_TINTS) if style is STYLES["tour"] else style["glass"]
        blind = _math(nt, "LESS_THAN", _noise(nt, _math(nt, "DIVIDE", u, bay_w), _math(nt, "DIVIDE", pz, floor_h)), BLIND_SHARE)
        blind = _math(nt, "MULTIPLY", blind, _math(nt, "SUBTRACT", 1.0, f))              # s'efface au loin, comme les fenêtres
        nt.links.new(_mix(nt, blind, pane, BLIND), mix.inputs[7])
        t3 = _math(nt, "FRACT", _math(nt, "MULTIPLY", t, 13.77))
        gear = _math(nt, "LESS_THAN", _noise(nt, _math(nt, "DIVIDE", px, 3.0), _math(nt, "DIVIDE", py, 3.0)), 0.08)   # blocs techniques : cases de 3 m
        near = _math(nt, "MINIMUM", _math(nt, "MAXIMUM", _math(nt, "DIVIDE", _math(nt, "SUBTRACT", GEAR_FAR, cam.outputs["View Z Depth"]), GEAR_FAR - GEAR_NEAR), 0.0), 1.0)
        gear = _math(nt, "MULTIPLY", gear, near)
        roof = _mix(nt, gear, _pick(nt, t3, ROOF_COLORS), (0.22, 0.22, 0.22))
        color = _mix(nt, _math(nt, "GREATER_THAN", nz, 0.9), color, roof)
    if style.get("roofscape") and palette == "realistic":
        zone = _noise(nt, _math(nt, "DIVIDE", px, ROOF_ZONE[0]), _math(nt, "DIVIDE", py, ROOF_ZONE[1]))
        unit = _math(nt, "LESS_THAN", _noise(nt, _math(nt, "DIVIDE", px, ROOF_UNIT), _math(nt, "DIVIDE", py, ROOF_UNIT)), ROOF_UNIT_SHARE)
        roof = _mix(nt, unit, _pick(nt, zone, ROOFSCAPE), (0.13, 0.13, 0.14))
        color = _mix(nt, _math(nt, "GREATER_THAN", nz, 0.9), color, roof)
    nt.links.new(color, base)
    # gloss=False (sans HDRI) : verre mat, sinon le ciel uni reflété dessine une bande d'horizon (0.7.4).
    # gloss=True (avec --hdri) : verre brillant, les vrais reflets du ciel HDRI le rendent crédible.
    r_k, m_k, spec = (-0.62, 0.5, 0.5) if gloss else (-0.25, 0.1, 0.2)
    nt.links.new(_math(nt, "MULTIPLY_ADD", cov, r_k, 0.7), bsdf.inputs["Roughness"])
    nt.links.new(_math(nt, "MULTIPLY", cov, m_k), bsdf.inputs["Metallic"])
    for name in ("Specular IOR Level", "Specular"):          # nom selon la version de Blender
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = spec
            break


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_photo(nt, bsdf, bid, width_m, height_m):
    """Pan de façade photographié, répété tous les width_m sur les murs et height_m en hauteur. Toit : gris uni."""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sp, sn = nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sp.inputs[0])
    nt.links.new(geo.outputs["Normal"], sn.inputs[0])
    u = _math(nt, "SUBTRACT", _math(nt, "MULTIPLY", sn.outputs[0], sp.outputs[1]), _math(nt, "MULTIPLY", sn.outputs[1], sp.outputs[0]))
    uv = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(_math(nt, "DIVIDE", u, width_m), uv.inputs[0])
    nt.links.new(_math(nt, "DIVIDE", sp.outputs[2], height_m), uv.inputs[1])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.join(ROOT, photo_textures.FOLDER, bid + ".jpg"), check_existing=True)
    nt.links.new(uv.outputs[0], tex.inputs["Vector"])
    color = _mix(nt, _math(nt, "GREATER_THAN", sn.outputs[2], 0.9), tex.outputs["Color"], (0.30, 0.28, 0.25))
    nt.links.new(color, bsdf.inputs["Base Color"])
    # Relief tiré de l'image : clair = mur en avant, sombre = vitrage en retrait et plus lisse. Une approximation, pas une mesure.
    grey = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(tex.outputs["Color"], grey.inputs[0])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.7
    bump.inputs["Distance"].default_value = 0.4
    nt.links.new(grey.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(_math(nt, "ADD", _math(nt, "MULTIPLY", grey.outputs[0], 0.6), 0.08), bsdf.inputs["Roughness"])


def apply(palette="realistic", gloss=False, vary=False):
    """Applique les façades à tous les matériaux de bâtiments. Retourne (réussis, [(matériau, erreur)])."""
    ok, ko = [], []
    for mat in list(bpy.data.materials):
        if mat.name.split(".")[0] in SKIP or getattr(mat, "node_tree", None) is None:
            continue
        try:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            if mat.name.startswith("relief~"):
                continue                                      # relief coloré : garde sa couleur unie, sans fenêtres
            photo = photo_textures.parse_key(mat.name)
            if photo:
                build_photo(mat.node_tree, bsdf, *photo)
            else:
                build(mat.node_tree, bsdf, style_for(mat.name), palette, gloss, vary)
            ok.append(mat.name)
        except Exception as e:                       # noqa: BLE001
            ko.append((mat.name, repr(e)))
    return ok, ko


def tag_buildings(objects):
    """Pose l'attribut « bati » (une valeur par bâtiment) sur les maillages de bâtiments. Retourne le nombre de maillages traités."""
    import numpy as np

    import islands
    done = 0
    for obj in objects:
        me = obj.data if getattr(obj, "type", "") == "MESH" else None
        if me is None or not me.materials or me.materials[0].name.split(".")[0] in SKIP or not len(me.polygons):
            continue
        pos = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", pos)
        loops = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", loops)
        sizes = np.empty(len(me.polygons), np.int32)
        me.polygons.foreach_get("loop_total", sizes)
        values = islands.island_values(pos.reshape(-1, 3), loops, sizes).astype(np.float32)
        me.attributes.new("bati", "FLOAT", "POINT").data.foreach_set("value", values)
        done += 1
    return done
