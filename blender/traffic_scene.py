"""Voitures animées dans la scène Blender (décor plausible : voir src/traffic.py). NON TESTÉ dans Blender 5.1 ; la logique de déplacement est testée dans tests/test_traffic.py.

Lit exports/<zone>_traffic.json (polylignes en mètres locaux, écrites par l'étape 14), crée une voiture 3D simple (carrosserie + habitacle) en 6 couleurs, puis déplace chaque voiture
à chaque image avec un gestionnaire frame_change_pre. Les voitures sont créées avant la brume pour en recevoir l'effet.
"""
import json
import os

import bpy
import traffic

Z_CAR = 0.52                                           # au-dessus des routes (0,35 à 0,55)


def _box(bm_mod, bm, cx, cy, cz, sx, sy, sz):
    return bm_mod.ops.create_cube(bm, size=1.0, matrix=_scale_loc(cx, cy, cz, sx, sy, sz))


def _scale_loc(cx, cy, cz, sx, sy, sz):
    from mathutils import Matrix
    m = Matrix.Diagonal((sx, sy, sz, 1.0))
    m.translation = (cx, cy, cz)
    return m


def _car_mesh(name, color):
    import bmesh
    bm = bmesh.new()
    _box(bmesh, bm, 0.0, 0.0, 0.45, 4.4, 1.8, 0.75)            # carrosserie (longueur le long de +X)
    _box(bmesh, bm, -0.2, 0.0, 1.05, 2.3, 1.6, 0.6)            # habitacle
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.6
    bsdf.inputs["Roughness"].default_value = 0.25
    mesh.materials.append(mat)
    return mesh


def build(json_path, fps, per_km=14.0, max_cars=600, seed=42, log=print):
    """Crée les voitures et le gestionnaire d'animation. Retourne le nombre de voitures (0 si pas de fichier)."""
    if not os.path.exists(json_path):
        log(f"Circulation : pas de {os.path.basename(json_path)} (relancer .\\run.ps1 run)")
        return 0
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    lanes = traffic.lanes_from_lines(data.get("lines", []))
    cars = traffic.plan_cars(lanes, per_km=per_km, max_cars=max_cars, seed=seed)
    meshes = [_car_mesh(f"car_{i}", c) for i, c in enumerate(traffic.CAR_COLORS)]
    coll = bpy.data.collections.new("traffic")
    bpy.context.scene.collection.children.link(coll)
    objs = []
    for k, car in enumerate(cars):
        o = bpy.data.objects.new(f"car_{k}", meshes[car["color"]])
        coll.objects.link(o)
        objs.append(o)

    def update(scene, *_):
        t = (scene.frame_current - 1) / float(fps)
        for o, car in zip(objs, cars):
            x, y, h = traffic.car_state(car, lanes, t)
            o.location = (x, y, Z_CAR)
            o.rotation_euler = (0.0, 0.0, h)

    bpy.app.handlers.frame_change_pre.append(update)
    update(bpy.context.scene)
    log(f"Circulation : {len(cars)} voitures sur {len(lanes) // 2} routes (décor plausible, pas du trafic réel)")
    return len(cars)
