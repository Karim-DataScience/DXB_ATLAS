"""Scène de drone Blender : importe le GLB de la zone, ajoute ciel, soleil et caméra, et anime une descente en spirale autour d'une tour,
de la cime jusqu'au sol (repères : exports/<zone>_landmarks.json produit par 14_export_3d).

    & "C:\\Program Files\\Blender Foundation\\Blender 5.1\\blender.exe" --python blender\\drone_scene.py -- --tower "Marina 101" --duration 20
    ... -- --tower "Marina 101" --duration 20 --render          (rend l'animation en PNG dans exports\\drone\\)

NON TESTÉ : ce script n'a pas pu être exécuté hors de Blender (les maths de trajectoire, elles, sont testées : src/dronepath.py).
Si une ligne échoue, envoie-moi le message d'erreur de la console Blender. Unités : mètres ; est = X, nord = Y, haut = Z (après import glTF).
"""
import argparse
import json
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
import dronepath  # noqa: E402


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", default="pilot_marina")
    ap.add_argument("--tower", default="", help="nom (ou partie du nom) d'un repère de landmarks.json ; défaut : la plus haute")
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--turns", type=float, default=1.5)
    ap.add_argument("--margin", type=float, default=60.0, help="distance (m) entre la façade et le drone")
    ap.add_argument("--top-over", type=float, default=40.0, help="départ au-dessus de la cime (m)")
    ap.add_argument("--end-height", type=float, default=4.0, help="altitude d'arrivée au sol (m)")
    ap.add_argument("--render", action="store_true")
    return ap.parse_args(argv)


def pick_tower(marks, name):
    if name:
        hit = [m for m in marks if name.lower() in (m.get("name") or "").lower()]
        if hit:
            return hit[0]
        print(f"Repère « {name} » introuvable ; repères disponibles : {[m['name'] for m in marks]}")
    return marks[0]


def setup_world(scene):
    world = bpy.data.worlds.new("Dubai")
    scene.world = world
    try:
        world.use_nodes = True                      # déprécié mais encore accepté selon les versions
    except Exception:                               # noqa: BLE001
        pass
    nodes = world.node_tree.nodes
    sky = nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(38)
        sky.sun_rotation = math.radians(210)
    except Exception:                               # noqa: BLE001
        pass
    bg = nodes.get("Background") or nodes.new("ShaderNodeBackground")
    world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])


def setup_sun(scene):
    light = bpy.data.lights.new("Soleil", "SUN")
    light.energy = 4.0
    obj = bpy.data.objects.new("Soleil", light)
    obj.rotation_euler = (math.radians(50), 0, math.radians(30))
    scene.collection.objects.link(obj)


def main():
    a = parse()
    glb = os.path.join(ROOT, "exports", f"{a.area}_lod1.glb")
    meta = os.path.join(ROOT, "exports", f"{a.area}_landmarks.json")
    if not (os.path.exists(glb) and os.path.exists(meta)):
        raise SystemExit(f"Manque {glb} ou {meta} : lance d'abord  .\\run.ps1 export")
    marks = json.load(open(meta, encoding="utf-8"))["landmarks"]
    tower = pick_tower(marks, a.tower)
    print("Tour :", tower)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    scene = bpy.context.scene
    setup_world(scene)
    setup_sun(scene)

    cx, cy, h = tower["east_m"], tower["north_m"], tower["height_m"]
    r = tower["radius_m"] + a.margin
    n = dronepath.frames(a.duration, a.fps)
    pts = dronepath.spiral_descent(cx, cy, h + a.top_over, a.end_height, r, r * 0.8, a.turns, n)

    cam_data = bpy.data.cameras.new("Drone")
    cam_data.lens = 24
    cam_data.clip_start, cam_data.clip_end = 1.0, 10000.0
    cam = bpy.data.objects.new("Drone", cam_data)
    target = bpy.data.objects.new("Cible", None)
    scene.collection.objects.link(cam)
    scene.collection.objects.link(target)
    scene.camera = cam
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    for i, p in enumerate(pts):
        frame = i + 1
        cam.location = p
        cam.keyframe_insert("location", frame=frame)
        target.location = dronepath.look_target(p, cx, cy, h, 2.0)
        target.keyframe_insert("location", frame=frame)
    scene.frame_start, scene.frame_end = 1, n
    scene.render.fps = a.fps
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    out_dir = os.path.join(ROOT, "exports", "drone")
    os.makedirs(out_dir, exist_ok=True)
    scene.render.filepath = os.path.join(out_dir, "frame_")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, f"{a.area}_drone.blend"))
    print(f"Scène enregistrée : {out_dir}  ({n} images, {dronepath.path_length(pts):.0f} m de trajectoire)")
    if a.render:
        bpy.ops.render.render(animation=True)


main()
