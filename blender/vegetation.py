"""Arbres instanciés : palmiers procéduraux (src/palm.py) et modèles Poly Haven (CC0, https://polyhaven.com) s'ils sont téléchargés.

Lit exports/<zone>_trees.json écrit par src/14_export_3d.py : [[x, y, "palm"|"tree", hauteur], ...] en mètres locaux.
"""
import json
import os
import random

import bpy
from mathutils import Vector

import palm
import scene_layers

TREE_MODELS = ("tree_small_02", "tree_small_02", "island_tree_01", "jacaranda_tree")   # répété = plus fréquent
SHRUB_MODELS = ("shrub_01", "shrub_02", "shrub_03", "shrub_04")


def _material(name, rgb, rough):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    return mat


def _mesh_object(collection, name, geometry, material):
    me = bpy.data.meshes.new(name)
    me.from_pydata(geometry[0], [], [list(t) for t in geometry[1]])
    me.materials.append(material)
    collection.objects.link(bpy.data.objects.new(name, me))


def _procedural(name, parts):
    col = bpy.data.collections.new(name)          # non reliée à la scène : visible seulement par ses instances
    for i, (geometry, material) in enumerate(parts):
        _mesh_object(col, f"{name}_{i}", geometry, material)
    return col


def _model(models_dir, name):
    """Importe un glTF dans une collection à part -> (collection, hauteur, z du pied), ou None."""
    path = os.path.join(models_dir, name, f"{name}.gltf")
    if not os.path.exists(path):
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    zs = [(o.matrix_world @ Vector(c)).z for o in new if o.type == "MESH" for c in o.bound_box]
    if not zs or max(zs) - min(zs) <= 0:
        return None
    col = bpy.data.collections.new(name)
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    col.instance_offset = (0.0, 0.0, min(zs))
    return col, max(zs) - min(zs), min(zs)


def apply(trees_json, models_dir, scene):
    """Retourne {type: nombre d'instances} et la liste des modèles utilisés."""
    with open(trees_json, encoding="utf-8") as f:
        items = json.load(f)["trees"]
    bark, leaf = _material("palmier_tronc", (0.19, 0.12, 0.07), 0.9), _material("palmier_palme", (0.07, 0.16, 0.04), 0.7)
    palms = []
    for seed in range(4):
        trunk, crown = palm.build(9.0, seed)
        palms.append((_procedural(f"palmier_{seed}", [(trunk, bark), (crown, leaf)]), 9.0))
    loaded = {n: _model(models_dir, n) for n in sorted(set(TREE_MODELS + SHRUB_MODELS))}
    trees = [(loaded[n][0], loaded[n][1]) for n in TREE_MODELS if loaded[n]]
    shrubs = [(loaded[n][0], loaded[n][1]) for n in SHRUB_MODELS if loaded[n]]
    if not trees:                                  # aucun modèle : arbre simple
        trunk, crown = scene_layers.tree(0.0, 0.0, 7.0, 2.2)
        trees = [(_procedural("arbre_simple", [(trunk, bark), (crown, leaf)]), 7.0)]
    holder = bpy.data.collections.new("vegetation")
    scene.collection.children.link(holder)
    rng = random.Random(42)
    counts = {"palm": 0, "tree": 0, "shrub": 0}

    def place(kind, proto, x, y, height):
        col, natural = proto
        o = bpy.data.objects.new(f"{kind}_{counts[kind]}", None)
        o.instance_type, o.instance_collection = "COLLECTION", col
        o.location = (x, y, 0.0)
        o.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 6.2832))
        s = height / natural * rng.uniform(0.9, 1.1)
        o.scale = (s, s, s)
        holder.objects.link(o)
        counts[kind] += 1

    for x, y, kind, height in items:
        if kind == "palm":
            place("palm", rng.choice(palms), x, y, height)
        else:
            place("tree", rng.choice(trees), x, y, height)
            if shrubs:                             # un arbuste au pied, à 1,5-3 m
                place("shrub", rng.choice(shrubs), x + rng.choice((-1, 1)) * rng.uniform(1.5, 3.0), y + rng.uniform(-2.5, 2.5),
                      rng.uniform(0.7, 1.4))
    return counts, sorted(n for n, v in loaded.items() if v)
