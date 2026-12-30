"""Matériaux procéduraux du sol, de l'eau, des routes, des sentiers et des arbres (remplacent les aplats de couleur du GLB).

Pas de texture à télécharger : variations de couleur par bruit en coordonnées monde (mètres), grain en relief (bump), eau à vaguelettes.
Les valeurs sont des points de départ à régler à l'œil. Sans `--hdri` (gloss=False) l'eau reste assez rugueuse pour ne pas dessiner d'horizon dans le reflet
du ciel uni ; avec un HDRI (gloss=True) elle devient brillante.

NON TESTÉ dans Blender 5.1 (structure testée avec une fausse API dans tests/test_surfaces.py). Un matériau en échec est laissé tel quel et signalé ;
`--no-surfaces` désactive tout.
"""
import os

import bpy

# a/b : deux couleurs entre lesquelles le bruit « patch » (taches de ~1/patch m) fait varier ; grain : fréquence du relief fin ; bump : force du relief.
RECIPES = {
    "ground": dict(a=(0.70, 0.62, 0.48), b=(0.87, 0.80, 0.65), patch=0.05, grain=3.0, rough=0.95, bump=0.15),      # sable
    "road": dict(a=(0.035, 0.035, 0.040), b=(0.085, 0.085, 0.090), patch=0.25, grain=6.0, rough=0.88, bump=0.25),    # asphalte
    "path": dict(a=(0.50, 0.47, 0.42), b=(0.66, 0.63, 0.57), patch=0.40, grain=5.0, rough=0.90, bump=0.20),         # dalles, sentiers
    "tree": dict(a=(0.10, 0.30, 0.12), b=(0.26, 0.50, 0.20), patch=0.35, grain=2.0, rough=0.80, bump=0.0),          # feuillage
    "trunk": dict(a=(0.25, 0.17, 0.11), b=(0.38, 0.28, 0.19), patch=1.0, grain=4.0, rough=0.90, bump=0.10),
    "beach": dict(a=(0.78, 0.70, 0.54), b=(0.90, 0.83, 0.66), patch=0.05, grain=3.0, rough=0.95, bump=0.15),         # zones d'usage du sol (scene_layers.land_kind)
    "plaza": dict(a=(0.58, 0.56, 0.52), b=(0.72, 0.70, 0.65), patch=0.30, grain=5.0, rough=0.88, bump=0.15),
    "urban": dict(a=(0.30, 0.29, 0.28), b=(0.42, 0.41, 0.39), patch=0.10, grain=4.0, rough=0.90, bump=0.10),        # zones bâties (béton), sans texture
    "grass": dict(a=(0.055, 0.14, 0.035), b=(0.13, 0.26, 0.07), patch=0.20, grain=4.0, rough=0.92, bump=0.10),
}
WATER = dict(color=(0.02, 0.22, 0.30), wave=0.12, ripple=1.5, bump=0.35, rough_gloss=0.04, rough_matte=0.30)
# Dégradé selon la distance au rivage (carte cuite par src/water_depth.py ; couleurs LINÉAIRES réglées sur les vidéos de référence : turquoise près de la côte, bleu profond au large)
# positions = distance / dmax (dmax = 250 m par défaut) : 0 = rivage, 1 = au large.
WATER_RAMP = ((0.00, (0.020, 0.360, 0.320)), (0.22, (0.012, 0.270, 0.300)), (0.55, (0.007, 0.150, 0.220)), (1.00, (0.003, 0.075, 0.140)))
WATER_ANIM_SPEED = 0.025                                   # vitesse des vagues : incrément de la 4e dimension du bruit par image
NAMES = set(RECIPES) | {"water"}

# Textures optionnelles (Poly Haven / ambientCG, CC0) : assets/textures/<couche>/color.jpg|png, normal.jpg|png (OpenGL), roughness.jpg|png, tile_m.txt (taille d'une répétition en mètres).
# Si le dossier de la couche contient au moins color.*, il remplace le bruit ; sinon repli sur le bruit procédural. Couches : ground, road, path (eau, arbres : procédural).
TEXTURE_LAYERS = ("ground", "road", "path", "beach", "plaza", "grass", "urban")
# Poly Haven (assets/polyhaven/textures/<nom>, voir get_polyhaven.ps1), prioritaire sur assets/textures : (nom, mètres par répétition, réglés à l'œil)
POLYHAVEN = {"ground": ("aerial_sand", 30.0), "road": ("aerial_asphalt_01", 30.0), "path": ("concrete_pavement", 3.0),
             "plaza": ("concrete_pavement_03", 3.0), "urban": ("concrete_pavement", 6.0), "beach": ("aerial_beach_01", 30.0)}
# (saturation, valeur) propres à ces textures : réglés sur les rendus 0.22.0 (sol rosé, chaussée trop claire). `tone.txt` dans le dossier reste prioritaire.
POLY_TONE = {"ground": (0.55, 1.08), "road": (0.20, 0.55), "path": (0.20, 0.85), "plaza": (0.30, 0.90), "urban": (0.10, 0.75), "beach": (0.70, 1.0)}
# Teinte multipliée (RVB linéaire) : le sable 0.24.0 mesurait (176, 170, 170) à l'écran, un gris rosé. Valeurs réglées à l'oeil.
POLY_TINT = {"ground": (1.0, 0.88, 0.66)}
FAR_NEAR, FAR_FAR = 150.0, 700.0       # m : au loin la texture fond vers sa couleur moyenne (sinon sa répétition dessine un motif)
STEMS = {"color": ("color", "Diffuse"), "normal": ("normal", "nor_gl"), "roughness": ("roughness", "Rough")}
TEXTURE_FALLBACK = {"beach": "ground", "plaza": "path"}          # pas de dossier beach/ : on réutilise ground/ (idem plaza -> path/) ; grass : sa propre texture ou bruit
DEFAULT_TILE_M = {"urban": 4.0, "ground": 6.0, "road": 5.0, "path": 2.0, "beach": 6.0, "plaza": 2.0, "grass": 3.0}
EXTS = (".jpg", ".jpeg", ".png")
# (saturation, valeur) appliqués à color.* : 1.0 = inchangé. L'asphalte et les dalles Poly Haven tirent sur le brun (moyenne RVB de asphalt_03 : 82, 67, 56) ; à Dubaï la
# chaussée est grise, donc on désature. Réglable par couche dans `tone.txt` (deux nombres : saturation valeur, ex. « 0.3 0.9 »).
DEFAULT_TONE = {"urban": (0.5, 0.9), "ground": (1.0, 1.0), "road": (0.35, 1.0), "path": (0.6, 1.0), "beach": (1.0, 1.0), "plaza": (0.6, 1.0), "grass": (1.0, 1.0)}


def _noise(nt, vector, scale, detail):
    n = nt.nodes.new("ShaderNodeTexNoise")
    nt.links.new(vector, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    return n.outputs["Fac"]


def _bump(nt, height, strength, bsdf):
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = 0.05
    nt.links.new(height, b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])


def _free(nt, sock):
    """Retire un lien existant (couleur importée du GLB) avant d'en poser un nouveau."""
    for link in list(sock.links):
        nt.links.remove(link)


def build_land(nt, bsdf, r):
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(_noise(nt, pos, r["patch"], 4.0), mix.inputs[0])
    mix.inputs[6].default_value = (*r["a"], 1.0)
    mix.inputs[7].default_value = (*r["b"], 1.0)
    _free(nt, bsdf.inputs["Base Color"])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = r["rough"]
    bsdf.inputs["Metallic"].default_value = 0.0
    if r["bump"] > 0:
        _bump(nt, _noise(nt, pos, r["grain"], 2.0), r["bump"], bsdf)


def _noise4d(nt, vector, scale, detail, speed):
    """Bruit 4D dont la 4e dimension avance avec l'image (pilote `frame`) : vagues qui bougent. Retombe sur le bruit statique si les pilotes ne sont pas disponibles."""
    n = nt.nodes.new("ShaderNodeTexNoise")
    try:
        n.noise_dimensions = "4D"
        fc = n.inputs["W"].driver_add("default_value")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = f"frame*{speed}"
    except Exception:                                       # noqa: BLE001
        pass
    nt.links.new(vector, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    return n.outputs["Fac"]


def _water_shore_colour(nt, bsdf, pos, shore):
    """Couleur de l'eau selon la distance au rivage : image cuite (octet = distance / dmax), lue en coordonnées monde, puis rampe de couleurs."""
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs["Vector"])
    coords = []
    for axis, o in (("X", shore["x0"]), ("Y", shore["y0"])):
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        nt.links.new(sep.outputs[axis], sub.inputs[0])
        sub.inputs[1].default_value = o
        div = nt.nodes.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        nt.links.new(sub.outputs[0], div.inputs[0])
        div.inputs[1].default_value = shore["w" if axis == "X" else "h"] * shore["res_m"]
        coords.append(div.outputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(coords[0], comb.inputs["X"])
    nt.links.new(coords[1], comb.inputs["Y"])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(shore["png_path"])
    tex.image.colorspace_settings.name = "Non-Color"
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"
    nt.links.new(comb.outputs["Vector"], tex.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    while len(els) < len(WATER_RAMP):
        els.new(0.5)
    for el, (pos_, col) in zip(els, WATER_RAMP):
        el.position = pos_
        el.color = (*col, 1.0)
    nt.links.new(tex.outputs["Color"], ramp.inputs["Fac"])
    _free(nt, bsdf.inputs["Base Color"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])


def build_water(nt, bsdf, gloss, shore=None, animate=False):
    w = WATER
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    _free(nt, bsdf.inputs["Base Color"])
    bsdf.inputs["Base Color"].default_value = (*w["color"], 1.0)
    bsdf.inputs["Roughness"].default_value = w["rough_gloss"] if gloss else w["rough_matte"]
    bsdf.inputs["Metallic"].default_value = 0.0
    waves = nt.nodes.new("ShaderNodeMath")                              # grandes ondulations + vaguelettes
    waves.operation = "ADD"
    nt.links.new(_noise(nt, pos, w["wave"], 3.0), waves.inputs[0])
    if animate:
        nt.links.new(_noise4d(nt, pos, w["ripple"], 2.0, WATER_ANIM_SPEED), waves.inputs[1])
    else:
        nt.links.new(_noise(nt, pos, w["ripple"], 2.0), waves.inputs[1])
    _bump(nt, waves.outputs[0], w["bump"], bsdf)
    if shore:
        _water_shore_colour(nt, bsdf, pos, shore)


def find_texture(folder, stem):
    for name in STEMS.get(stem, (stem,)):
        for ext in EXTS:
            f = os.path.join(folder, name + ext)
            if os.path.exists(f):
                return f
    return None


def polyhaven_folder(texture_dir, layer):
    """Dossier Poly Haven de la couche, voisin de `texture_dir`, ou None."""
    if layer not in POLYHAVEN:
        return None
    folder = os.path.join(os.path.dirname(os.path.abspath(texture_dir)), "polyhaven", "textures", POLYHAVEN[layer][0])
    return folder if find_texture(folder, "color") else None


def tile_size(folder, layer):
    try:
        with open(os.path.join(folder, "tile_m.txt"), encoding="utf-8") as f:
            v = float(f.read().strip().replace(",", "."))
        if v > 0:
            return v
    except (OSError, ValueError):
        pass
    if layer in POLYHAVEN and os.path.basename(os.path.normpath(folder)) == POLYHAVEN[layer][0]:
        return POLYHAVEN[layer][1]
    return DEFAULT_TILE_M[layer]


def tone(folder, layer):
    try:
        with open(os.path.join(folder, "tone.txt"), encoding="utf-8") as f:
            sat, val = (float(x.replace(",", ".")) for x in f.read().split()[:2])
        if sat >= 0 and val > 0:
            return sat, val
    except (OSError, ValueError):
        pass
    if layer in POLYHAVEN and os.path.basename(os.path.normpath(folder)) == POLYHAVEN[layer][0]:
        return POLY_TONE[layer]
    return DEFAULT_TONE[layer]


def linear_mean(pixels, channels=4):
    """Couleur moyenne LINÉAIRE d'une image sRGB donnée à plat (échantillonnée)."""
    step = channels * max(1, len(pixels) // channels // 20000)
    total, n = [0.0, 0.0, 0.0], 0
    for i in range(0, len(pixels) - channels + 1, step):
        for c in range(3):
            v = pixels[i + c]
            total[c] += v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        n += 1
    return tuple(t / max(n, 1) for t in total)


def _fade_to_mean(nt, image_node):
    """Couleur de la texture près de la caméra, couleur moyenne au loin."""
    img = image_node.image
    pixels = [0.0] * len(img.pixels)
    img.pixels.foreach_get(pixels)
    cam = nt.nodes.new("ShaderNodeCameraData")
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs[1].default_value = FAR_NEAR
    ramp.inputs[2].default_value = FAR_FAR
    nt.links.new(cam.outputs["View Z Depth"], ramp.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(ramp.outputs[0], mix.inputs[0])
    nt.links.new(image_node.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (*linear_mean(pixels, img.channels), 1.0)
    return mix.outputs[2]


def build_textured(nt, bsdf, folder, layer):
    """Texture projetée en coordonnées monde (X, Y) : pas besoin de UV sur le sol et les routes."""
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    s = 1.0 / tile_size(folder, layer)
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])

    def image(stem, srgb):
        f = find_texture(folder, stem)
        if not f:
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(f)
        n.image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    col = image("color", True)
    _free(nt, bsdf.inputs["Base Color"])
    sat, val = tone(folder, layer)
    colour = col.outputs["Color"]
    if "polyhaven" in folder:
        try:
            colour = _fade_to_mean(nt, col)
        except Exception as e:                       # noqa: BLE001
            print("Fondu lointain ignoré :", repr(e))
    if (sat, val) != (1.0, 1.0):
        hs = nt.nodes.new("ShaderNodeHueSaturation")
        hs.inputs["Saturation"].default_value = sat
        hs.inputs["Value"].default_value = val
        nt.links.new(colour, hs.inputs["Color"])
        colour = hs.outputs["Color"]
    if "polyhaven" in folder and layer in POLY_TINT:
        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        nt.links.new(colour, tint.inputs[6])
        tint.inputs[7].default_value = (*POLY_TINT[layer], 1.0)
        colour = tint.outputs[2]
    nt.links.new(colour, bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.0
    rough = image("roughness", False)
    if rough:
        nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = RECIPES[layer]["rough"]
    nor = image("normal", False)
    if nor:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def apply(gloss=False, texture_dir=None, shore=None, animate=False):
    """Applique les matériaux d'environnement. Retourne (réussis, [(matériau, erreur)])."""
    ok, ko = [], []
    for mat in list(bpy.data.materials):
        key = mat.name.split(".")[0]
        if key not in NAMES or getattr(mat, "node_tree", None) is None:
            continue
        try:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None:
                continue
            folder = None
            if texture_dir and key in TEXTURE_LAYERS:
                for cand in (key, TEXTURE_FALLBACK.get(key)):
                    if cand and find_texture(os.path.join(texture_dir, cand), "color"):
                        folder = os.path.join(texture_dir, cand)
                        break
            if texture_dir:
                folder = polyhaven_folder(texture_dir, key) or folder
            if key == "water":
                build_water(mat.node_tree, bsdf, gloss, shore=shore, animate=animate)
            elif folder and find_texture(folder, "color"):
                build_textured(mat.node_tree, bsdf, folder, key)
            else:
                build_land(mat.node_tree, bsdf, RECIPES[key])
            ok.append(mat.name)
        except Exception as e:                       # noqa: BLE001
            ko.append((mat.name, repr(e)))
    return ok, ko
