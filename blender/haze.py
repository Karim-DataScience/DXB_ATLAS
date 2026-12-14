"""Brume atmosphérique sur TOUTE la scène (bâtiments, modèles, sol, eau) : chaque matériau est mélangé vers la couleur de l'horizon selon la distance à la caméra.

Un Mix Shader est inséré juste avant la sortie « Surface » de chaque matériau : [shader d'origine] <-> [émission couleur d'horizon], facteur = distance (profondeur de vue) normalisée
entre `near` et `far`. La couleur d'horizon est mesurée sur le HDRI (bande autour de l'équateur) : le lointain se fond dans le ciel au lieu de s'arrêter net.
NON TESTÉ dans Blender 5.1 (structure testée avec une fausse API dans tests/test_haze.py).
"""
import bpy

DEFAULT_COLOR = (0.55, 0.62, 0.78)          # ciel de repli (Nishita), linéaire
DEFAULT_NEAR, DEFAULT_FAR = 1000.0, 6000.0


def horizon_color(pixels, band=0.015):
    """Couleur (r, g, b) linéaire de la bande d'horizon d'une image équirectangulaire : médiane des lignes autour de l'équateur. pixels : tableau (hauteur, largeur, >=3)."""
    import numpy as np
    h = pixels.shape[0]
    half = max(1, int(band * h))
    rows = pixels[h // 2 - half: h // 2 + half, :, :3].reshape(-1, 3)
    return tuple(float(v) for v in np.median(rows, axis=0))


def image_horizon_color(img):
    import numpy as np
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return horizon_color(buf.reshape(h, w, 4))


def wrap_material(mat, color, near, far):
    """Insère la brume devant la sortie du matériau ; retourne False s'il n'y a rien à faire (pas de nœuds, sortie sans shader)."""
    nt = getattr(mat, "node_tree", None)
    if nt is None:
        return False
    done = False
    for out in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
        sock = out.inputs["Surface"]
        if not sock.is_linked:
            continue
        src = sock.links[0].from_socket
        nt.links.remove(sock.links[0])
        cam = nt.nodes.new("ShaderNodeCameraData")
        rng = nt.nodes.new("ShaderNodeMapRange")
        rng.clamp = True
        rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = near, far
        rng.inputs["To Min"].default_value, rng.inputs["To Max"].default_value = 0.0, 1.0
        nt.links.new(cam.outputs["View Z Depth"], rng.inputs["Value"])
        emit = nt.nodes.new("ShaderNodeEmission")
        emit.inputs["Color"].default_value = (*color, 1.0)
        emit.inputs["Strength"].default_value = 1.0
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(rng.outputs["Result"], mix.inputs[0])
        nt.links.new(src, mix.inputs[1])
        nt.links.new(emit.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], sock)
        done = True
    return done


def apply(color=DEFAULT_COLOR, near=DEFAULT_NEAR, far=DEFAULT_FAR):
    """Applique la brume à tous les matériaux. Retourne (nombre enveloppés, [(matériau, erreur)])."""
    n, ko = 0, []
    for mat in list(bpy.data.materials):
        try:
            n += int(wrap_material(mat, color, near, far))
        except Exception as e:                       # noqa: BLE001
            ko.append((mat.name, repr(e)))
    return n, ko
