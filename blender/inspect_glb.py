"""Inspecte les matériaux d'un GLB : textures, transparence, normales inversées.

Usage (depuis D:\\DXB_ATLAS) :
  & $B -b --python blender\\inspect_glb.py -- assets\\models\\princess_tower\\model.glb

NON TESTÉ : écrit sans pouvoir lancer Blender. Lecture seule, ne modifie rien.
"""
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    sys.exit("Donner le chemin du .glb après --")
path = os.path.abspath(argv[0])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=path)

print("\n===== MATÉRIAUX =====")
for mat in bpy.data.materials:
    info = {"name": mat.name, "users": mat.users}
    for attr in ("surface_render_method", "blend_method", "use_backface_culling"):
        if hasattr(mat, attr):
            info[attr] = getattr(mat, attr)
    imgs, alpha_linked, base = [], False, None
    if mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                im = n.image
                imgs.append((im.name, tuple(im.size), bool(im.packed_file), im.source))
            if n.type == "BSDF_PRINCIPLED":
                base = tuple(round(v, 2) for v in n.inputs["Base Color"].default_value)
                info["alpha"] = round(n.inputs["Alpha"].default_value, 2)
                info["transmission"] = round(n.inputs["Transmission Weight"].default_value, 2) \
                    if "Transmission Weight" in n.inputs else None
                info["metallic"] = round(n.inputs["Metallic"].default_value, 2)
                alpha_linked = n.inputs["Alpha"].is_linked
    info["base_color"] = base
    info["alpha_lié_texture"] = alpha_linked
    info["textures"] = imgs if imgs else "AUCUNE"
    print(info)

print("\n===== OBJETS (par matériau : faces, % normales vers l'intérieur) =====")
for ob in bpy.data.objects:
    if ob.type != "MESH":
        continue
    me = ob.data
    if not me.polygons:
        continue
    centre = sum((v.co for v in me.vertices), Vector()) / len(me.vertices)
    zs = [(ob.matrix_world @ v.co).z for v in me.vertices]
    print(f"--- {ob.name}: z de {min(zs):.1f} à {max(zs):.1f} (unités du modèle), {len(me.vertices)} sommets")
    stats = {}
    for p in me.polygons:
        slot = ob.material_slots[p.material_index].name if ob.material_slots else "-"
        n_tot, n_in = stats.get(slot, (0, 0))
        vers_interieur = p.normal.dot(p.center - centre) < 0
        stats[slot] = (n_tot + 1, n_in + int(vers_interieur))
    for slot, (n, n_in) in sorted(stats.items(), key=lambda kv: -kv[1][0])[:6]:
        print(f"{ob.name[:32]:32s} {slot[:32]:32s} faces={n:6d} intérieur={100 * n_in / n:5.1f}%")
