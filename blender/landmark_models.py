"""Place dans la scène les modèles GLB du manifeste assets/models/models.json à la position du bâtiment repère (voir src/models.py).

Le GLB importé est en Y haut (glTF) : l'importateur de Blender le convertit en Z haut. Le centre du corps du modèle est posé sur le centre du bâtiment de l'index,
le pied au sol, avec l'échelle qui ramène le modèle à la hauteur de l'index (sauf écart < 2 % ou `height_m: "native"`). NON TESTÉ dans Blender 5.1.
"""
import os

import bpy
import model_fit
import models


def _world_points(objs):
    pts = []
    for o in objs:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        pts.extend(tuple(mw @ v.co) for v in o.data.vertices)
    return pts


def _style(materials, spec):
    for mat in bpy.data.materials:
        for key, s in spec.items():
            if mat.name == key or mat.name.startswith(key + "."):
                bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat.node_tree else None
                if bsdf is None:
                    continue
                for key, sock in (("color", "Base Color"), ("metallic", "Metallic"), ("roughness", "Roughness")):
                    if key in s and not bsdf.inputs[sock].is_linked:          # une entrée liée à une texture (modèle fourni avec ses textures) n'est pas écrasée
                        bsdf.inputs[sock].default_value = (*s[key], 1.0) if key == "color" else s[key]


def _proxy(root, spec, pts, center, zmin, native_h, label):
    """Noyau vitré : cylindre (ou pavé) à l'intérieur du modèle, qui montre des fenêtres derrière les ouvertures. Matériau : celui de la scène nommé `material` (façade procédurale), sinon verre sombre."""
    z1 = zmin + spec.get("height_ratio", 0.86) * native_h
    if spec.get("shape", "cylinder") == "box":
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        k = spec.get("radius_scale", 0.88)
        verts, faces = models.box_mesh(center, zmin, z1, k * (max(xs) - min(xs)) / 2, k * (max(ys) - min(ys)) / 2)
    else:
        r = spec.get("radius_m") or models.body_radius(pts, center) * spec.get("radius_scale", 0.88)
        verts, faces = models.cylinder_mesh(center, zmin, z1, r)
    mesh = bpy.data.meshes.new(f"proxy_{label}")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(f"proxy_{label}", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = root
    mat = bpy.data.materials.get(spec.get("material", "tour"))
    if mat is None:
        mat = bpy.data.materials.new(f"proxy_{label}")
        mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (0.03, 0.06, 0.10, 1.0)
        bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value = 0.6, 0.1
    mesh.materials.append(mat)


def _make_opaque(mat):
    """Coupe la transparence d'un matériau (alpha lié à une texture débranché, alpha 1) : diagnostic des grilles/vitres importées en mode BLEND."""
    if not mat.node_tree:
        return
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        for link in list(bsdf.inputs["Alpha"].links):
            mat.node_tree.links.remove(link)
        bsdf.inputs["Alpha"].default_value = 1.0
    for attr, val in (("surface_render_method", "DITHERED"), ("blend_method", "OPAQUE")):
        try:
            setattr(mat, attr, val)
        except (AttributeError, TypeError):
            pass


def apply(manifest_path, index, models_dir, log=print, extra_hide=None, extra_opaque=None, extra_flip=None, extra_material_from=None, fit_report=False):
    """Retourne (placés, [(bâtiment, raison du refus)])."""
    if not os.path.exists(manifest_path):
        return [], []
    with open(manifest_path, encoding="utf-8-sig") as f:
        entries, errs = models.load_manifest(f.read())
    placed, skipped = [], [("manifeste", e) for e in errs]
    for e in entries:
        b = models.resolve_building(index, e["building"], exact_only=True)
        f = os.path.join(models_dir, e["file"])
        if b is None:
            skipped.append((e["building"], "absent de l'index"))
            continue
        if not os.path.exists(f):
            skipped.append((e["building"], f"fichier introuvable : {f}"))
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f)
        new = [o for o in bpy.data.objects if o not in before]
        center, zmin, native_h = models.body_metrics(_world_points(new))
        target_h = b["height_m"] if e["height_m"] is None else (native_h if e["height_m"] == "native" else e["height_m"])
        scale = models.choose_scale(native_h, target_h)
        rot, off = e["rotation_deg"], list(e["offset_m"])
        if e.get("fit") == "auto" or fit_report:
            ring = b.get("ring_m")
            res = model_fit.fit(model_fit.band_xy(_world_points(new)), center, ring, scale, (b["east_m"], b["north_m"]), rot, off) if ring else None
            if res is None:
                log(f"  fit {b['name']}: impossible (index sans empreinte `ring_m` : relancer .\\run.ps1 run)")
            else:
                log(f"  fit {b['name']}: actuel rot {rot:.0f} deg IoU {res['current_iou']:.2f} | meilleur rot {res['best_rot']:.1f} deg, decalage "
                    f"({res['best_offset'][0]:+.1f}, {res['best_offset'][1]:+.1f}) m, IoU {res['best_iou']:.2f} | rotations equivalentes {[round(t) for t in res['ties']][:6]} | aire corps modele / empreinte {res['area_ratio']}")
                if e.get("fit") == "auto":
                    rot, off = res["best_rot"], list(res["best_offset"])
                    log(f'  fit {b["name"]}: a figer dans models.json -> "rotation_deg": {rot:.1f}, "offset_m": [{off[0]:.1f}, {off[1]:.1f}]')
        p = models.placement(center, zmin, (b["east_m"], b["north_m"]), scale, rot, off)
        root = bpy.data.objects.new("model_" + "".join(c if c.isalnum() else "_" for c in e["building"]), None)
        bpy.context.scene.collection.objects.link(root)
        for o in new:
            if o.parent is None:
                o.parent = root
        root.location, root.scale, root.rotation_euler = p["location"], (scale,) * 3, (0.0, 0.0, p["rotation_z"])
        _style(None, e["materials"])
        hide = set(e.get("hide", [])) | set((extra_hide or {}).get(e["building"], []))
        opaque = set(e.get("opaque", [])) | set((extra_opaque or {}).get(e["building"], []))
        flip = set(e.get("flip", [])) | set((extra_flip or {}).get(e["building"], []))
        for o in new:
            if models.base_name(o.name) in hide:
                o.hide_render = o.hide_viewport = True
                log(f"  hidden: {o.name}")
            if o.type == "MESH" and models.base_name(o.name) in flip:
                o.data.flip_normals()
                log(f"  flipped: {o.name}")
            if o.type == "MESH" and opaque:
                for slot in o.material_slots:
                    if slot.material and models.base_name(slot.material.name) in opaque:
                        _make_opaque(slot.material)
                        log(f"  opaque: {slot.material.name}")
        if e.get("proxy") is not None:
            _proxy(root, e["proxy"], _world_points(new), center, zmin, native_h, root.name)
        mat_from = {**e.get("material_from", {}), **(extra_material_from or {}).get(e["building"], {})}
        if mat_from:
            by_name = {}
            for o in new:
                if o.type == "MESH":
                    by_name.setdefault(models.base_name(o.name), []).append(o)
            for tgt, src in mat_from.items():
                mat = next((sl.material for o in by_name.get(src, []) for sl in o.material_slots if sl.material), None)
                if mat is None or not by_name.get(tgt):
                    log(f"  material: {tgt} <- {src} impossible (objet ou matériau absent)")
                    continue
                for o in by_name[tgt]:
                    for sl in o.material_slots:
                        sl.material = mat
                log(f"  material: {tgt} <- {src}")
        placed.append(f"{b['name']} : {native_h:.0f} m -> échelle {scale:.3f}")
        log(f"Modèle placé : {placed[-1]}")
    return placed, skipped
