r"""Scène de drone Blender : importe le GLB de la zone, ajoute ciel, soleil et caméra, et anime une descente en spirale autour d'un bâtiment,
de la cime jusqu'au sol. Le bâtiment se choisit par son nom (index exports/<zone>_buildings_index.json) ou par sa position.

    & "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe" --python blender\drone_scene.py -- --tower "Time Place" --duration 20 --preview
    ... -- --tower "Marina 101" --still 300                       (une seule image, pour régler lumière et cadrage)
    ... -- --name "Time Place" --lonlat 55.1412,25.0801 --height 220 --radius 35   (bâtiment absent des données : position donnée à la main)
    ... -- --tower "Marina 101" --duration 20 --render            (rend toute l'animation en PNG dans exports\drone\)

--preview : une image sur 20 (rapide). --still N : image N seulement (exports\drone\still_N.png). Réglages de lumière : --sun, --exposure.
Testé le 8 décembre 2026 sur Blender 5.1.1 (import, caméra, 600 images rendues). Unités : mètres ; est = X, nord = Y, haut = Z.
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
sys.path.insert(0, HERE)
import buildings_index  # noqa: E402
import dronepath  # noqa: E402
import mesh3d  # noqa: E402
import sunpos  # noqa: E402


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--area", default="pilot_marina")
    ap.add_argument("--tower", default="", help="nom (ou partie du nom) d'un bâtiment nommé de l'index ; défaut : la plus haute tour repère")
    ap.add_argument("--name", default="", help="nom affiché quand le bâtiment est donné par --lonlat")
    ap.add_argument("--lonlat", default="", help="LON,LAT du bâtiment s'il est absent des données (clic droit dans Google Maps : « lat, lon » à inverser)")
    ap.add_argument("--height", type=float, default=0.0, help="hauteur (m) du bâtiment donné par --lonlat")
    ap.add_argument("--radius", type=float, default=30.0, help="rayon d'emprise (m) du bâtiment donné par --lonlat")
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--turns", type=float, default=1.5)
    ap.add_argument("--margin", type=float, default=60.0, help="distance (m) entre la façade et le drone")
    ap.add_argument("--start-deg", type=float, default=0.0, help="spirale : angle de départ (0 = à l'est, 90 = au nord)")
    ap.add_argument("--top-over", type=float, default=40.0, help="départ au-dessus de la cime (m)")
    ap.add_argument("--aim-height", type=float, default=0.0, help="spirale : hauteur maximale visée (m) ; 0 = la cime. Utile sous une longue flèche, ex. 680 pour Burj Khalifa")
    ap.add_argument("--end-height", type=float, default=4.0, help="altitude d'arrivée au sol (m)")
    ap.add_argument("--sun", type=float, default=2.5, help="intensité du soleil (le rendu du 8 décembre, à 4,0, était délavé)")
    ap.add_argument("--exposure", type=float, default=-0.8, help="exposition en EV (négatif = plus sombre)")
    ap.add_argument("--no-facades", action="store_true", help="désactive les fenêtres procédurales (blender/facades.py)")
    ap.add_argument("--palette", choices=["realistic", "class"], default="realistic",
                    help="realistic : couleurs de mur et de vitrage par type de bâtiment ; class : couleurs de débogage par classe (tours roses...)")
    ap.add_argument("--shot", choices=["spiral", "travelling"], default="spiral", help="spiral : descente autour d'une tour (--tower) ; travelling : vol le long de points de passage (--waypoints)")
    ap.add_argument("--waypoints", default="", help="points de passage séparés par ; : nom de bâtiment ou est,nord en mètres, avec altitude optionnelle @m. Ex. \"Marina 101@120;Princess Tower@80;300,-200@40\"")
    ap.add_argument("--alt", type=float, default=90.0, help="altitude (m) des points de passage sans @altitude")
    ap.add_argument("--look-ahead", type=float, default=220.0, help="travelling : distance (m) du point visé, devant le drone")
    ap.add_argument("--pitch", type=float, default=10.0, help="travelling : inclinaison du regard vers le bas (degrés)")
    ap.add_argument("--no-ease", action="store_true", help="travelling : vitesse constante dès la première image (sans départ ni arrivée adoucis)")
    ap.add_argument("--engine", choices=["eevee", "cycles"], default="eevee", help="eevee : rapide (aperçus) ; cycles : lumière réelle, reflets, ombres douces (rendu final, GPU OptiX si disponible)")
    ap.add_argument("--samples", type=int, default=128, help="cycles : échantillons max par image (adaptatifs + débruitage)")
    ap.add_argument("--texture-limit", default="2048", choices=["OFF", "512", "1024", "2048", "4096"], help="cycles : taille max des textures au rendu (comme les mips d'un jeu : 4K inutiles en 1080p)")
    ap.add_argument("--no-haze", action="store_true", help="désactive la brume atmosphérique (blender/haze.py)")
    ap.add_argument("--haze-near", type=float, default=1000.0, help="distance (m) où la brume commence")
    ap.add_argument("--haze-far", type=float, default=6000.0, help="distance (m) où tout est fondu dans la couleur de l'horizon")
    ap.add_argument("--hide-mesh", action="append", default=[], metavar="BÂTIMENT=mesh_1,mesh_2", help="diagnostic : masque ces objets d'un modèle 3D (répétable)")
    ap.add_argument("--opaque-mesh", action="append", default=[], metavar="BÂTIMENT=mesh_1,mesh_2", help="diagnostic : rend ces matériaux d'un modèle 3D opaques (répétable)")
    ap.add_argument("--flip-mesh", action="append", default=[], metavar="BÂTIMENT=mesh_1,mesh_2", help="diagnostic : inverse les normales de ces objets d'un modèle 3D (répétable)")
    ap.add_argument("--material-from", action="append", default=[], metavar="BÂTIMENT=mesh_2:mesh_3", help="diagnostic/correction : l'objet cible prend le matériau de l'objet source d'un modèle 3D (répétable)")
    ap.add_argument("--fit-report", action="store_true", help="diagnostic : IoU entre chaque modèle 3D et l'empreinte de son bâtiment, meilleure rotation et meilleur décalage")
    ap.add_argument("--static-water", action="store_true", help="eau sans vagues animées (par défaut : bruit 4D piloté par l'image)")
    ap.add_argument("--exposure-end", type=float, default=None, help="exposition finale : rampe linéaire de --exposure (image 1) à cette valeur (dernière image) ; utile pour les descentes qui finissent à l'ombre des tours")
    ap.add_argument("--no-traffic", action="store_true", help="sans voitures animées")
    ap.add_argument("--cars-per-km", type=float, default=14.0, help="voitures par km et par sens (décor)")
    ap.add_argument("--no-models", action="store_true", help="ne pas placer les modèles 3D de assets/models/models.json")
    ap.add_argument("--no-surfaces", action="store_true", help="garde les aplats de couleur du sol, de l'eau, des routes et des arbres (blender/surfaces.py)")
    ap.add_argument("--hdri", default="", help="fichier .hdr/.exr (Poly Haven, CC0) : ciel et reflets réels ; active le verre brillant. Ex. assets\\hdri\\ciel.hdr")
    ap.add_argument("--no-variation", action="store_true", help="façades et toitures identiques d'un bâtiment à l'autre (ancien rendu)")
    ap.add_argument("--no-sun-align", action="store_true", help="garder l'ancienne orientation fixe du soleil au lieu de celle du HDRI")
    ap.add_argument("--hdri-rotation", type=float, default=0.0, help="rotation Z du ciel HDRI (degrés)")
    ap.add_argument("--preview", action="store_true", help="une image sur 20")
    ap.add_argument("--still", type=int, default=0, help="rendre uniquement cette image")
    ap.add_argument("--render", action="store_true")
    return ap.parse_args(argv)


def choose_target(a):
    """Retourne (nom, est, nord, hauteur, rayon)."""
    meta = os.path.join(ROOT, "exports", f"{a.area}_landmarks.json")
    idx = os.path.join(ROOT, "exports", f"{a.area}_buildings_index.json")
    if a.lonlat:
        lon, lat = (float(x) for x in a.lonlat.split(","))
        c = json.load(open(meta, encoding="utf-8"))["center_lonlat"]
        east, north = mesh3d.to_local(lon, lat, c[0], c[1])
        if a.height <= 0:
            raise SystemExit("Avec --lonlat il faut aussi --height (hauteur du bâtiment en mètres).")
        return a.name or "bâtiment", east, north, a.height, a.radius
    index = buildings_index.load_index(idx)
    marks = json.load(open(meta, encoding="utf-8"))["landmarks"]
    if a.tower:
        hits = buildings_index.search(index, a.tower)
        if hits:
            if len(hits) > 1:
                print("Plusieurs bâtiments correspondent (le plus haut est retenu) :", [(h["name"], h["height_m"]) for h in hits])
            h = hits[0]
            return h["name"], h["east_m"], h["north_m"], h["height_m"], h["radius_m"]
        raise SystemExit(f"« {a.tower} » introuvable dans l'index (absent d'OSM/Overture sous ce nom). "
                         "Donne sa position : --name \"...\" --lonlat LON,LAT --height H")
    m = marks[0]
    return m["name"], m["east_m"], m["north_m"], m["height_m"], m["radius_m"]


def setup_world(scene, hdri="", rotation=0.0):
    world = bpy.data.worlds.new("Dubai")
    scene.world = world
    try:
        world.use_nodes = True                      # déprécié (retiré en 6.0) mais encore nécessaire en 5.1 pour créer les nœuds
    except Exception:                               # noqa: BLE001
        pass
    nodes = world.node_tree.nodes
    if hdri:
        env = nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri)
        mp, tc = nodes.new("ShaderNodeMapping"), nodes.new("ShaderNodeTexCoord")
        mp.inputs["Rotation"].default_value[2] = math.radians(rotation)
        world.node_tree.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        world.node_tree.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        bg = nodes.get("Background") or nodes.new("ShaderNodeBackground")
        try:                                        # sous l'horizon, le HDRI montre un « sol » sombre : on le remplace par la couleur d'horizon, comme le lointain brumeux
            import haze
            hc = haze.image_horizon_color(env.image)
            sep = nodes.new("ShaderNodeSeparateXYZ")
            rng = nodes.new("ShaderNodeMapRange")
            rng.clamp = True
            rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = 0.0, -0.04
            mix = nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.inputs[7].default_value = (*hc, 1.0)
            world.node_tree.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
            world.node_tree.links.new(sep.outputs["Z"], rng.inputs["Value"])
            world.node_tree.links.new(rng.outputs["Result"], mix.inputs[0])
            world.node_tree.links.new(env.outputs["Color"], mix.inputs[6])
            world.node_tree.links.new(mix.outputs[2], bg.inputs["Color"])
        except Exception as e:                      # noqa: BLE001
            print("Ciel sous l'horizon non corrigé :", repr(e))
            world.node_tree.links.new(env.outputs["Color"], bg.inputs["Color"])
        return env.image                            # pour mesurer la couleur d'horizon (blender/haze.py)
    sky = nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(38)
        sky.sun_rotation = math.radians(210)
    except Exception:                               # noqa: BLE001
        pass
    bg = nodes.get("Background") or nodes.new("ShaderNodeBackground")
    world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])


def hdri_sun(img):
    """(azimut°, élévation°) du soleil dans l'image HDRI, ou None."""
    import numpy as np
    w, h = img.size
    px = np.empty(w * h * img.channels, np.float32)
    img.pixels.foreach_get(px)
    return sunpos.sun_direction(px.reshape(h, w, img.channels))


def setup_sun(scene, strength, direction=None, sky_rotation=0.0):
    light = bpy.data.lights.new("Soleil", "SUN")
    light.energy = strength
    obj = bpy.data.objects.new("Soleil", light)
    obj.rotation_euler = sunpos.lamp_rotation(*direction, sky_rotation) if direction else (math.radians(50), 0, math.radians(30))
    scene.collection.objects.link(obj)


def setup_look(scene, exposure):
    """Couleurs : le premier rendu était délavé (tout tirait vers le blanc). Transformation AgX, contraste moyen-fort, exposition réduite."""
    vs = scene.view_settings
    for name in ("AgX", "Filmic", "Standard"):
        try:
            vs.view_transform = name
            break
        except TypeError:
            continue
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - High Contrast"):
        try:
            vs.look = look
            break
        except TypeError:
            continue
    vs.exposure = exposure


def configure_cycles(scene, samples, texture_limit):
    """Cycles sur GPU (OptiX puis CUDA), échantillonnage adaptatif, débruitage OptiX (repli OpenImageDenoise), arbre de lumière, limite de texture."""
    scene.render.engine = "CYCLES"
    scene.render.use_persistent_data = True   # garde la géométrie (arbres compris) d'une image à l'autre
    cy = scene.cycles
    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    for attr, val in (("denoiser", "OPTIX"), ("use_light_tree", True), ("texture_limit_render", texture_limit)):
        try:
            setattr(cy, attr, val)
        except (TypeError, AttributeError) as e:
            print(f"Cycles : réglage {attr} ignoré ({e})")
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces = 6, 3, 4, 6
    dev = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = dt
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type != "CPU"]
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type != "CPU"
                    cy.device, dev = "GPU", f"{dt} : {', '.join(d.name for d in gpus)}"
                    break
            except Exception:                       # noqa: BLE001
                continue
    except Exception as e:                          # noqa: BLE001
        print("Cycles : GPU non configuré :", repr(e))
    print(f"Moteur Cycles : {samples} échantillons max, périphérique {dev}, textures <= {texture_limit}")


def main():
    a = parse()
    glb = os.path.join(ROOT, "exports", f"{a.area}_lod1.glb")
    if not os.path.exists(glb):
        raise SystemExit(f"Manque {glb} : lance d'abord  .\\run.ps1 export")
    if a.shot == "travelling":
        name, cx, cy, h, rad = "travelling", 0.0, 0.0, 0.0, 0.0
        index = buildings_index.load_index(os.path.join(ROOT, "exports", f"{a.area}_buildings_index.json"))
        if not a.waypoints:
            raise SystemExit("--shot travelling demande --waypoints \"A@alt;B@alt;...\" (noms de bâtiments ou est,nord en mètres)")
        try:
            import models
            wp = dronepath.resolve_waypoints(dronepath.parse_waypoints(a.waypoints),
                                             lambda nm: (lambda b: (b["east_m"], b["north_m"], b["height_m"]) if b else None)(models.resolve_building(index, nm)), a.alt)
        except ValueError as e:
            raise SystemExit(f"--waypoints : {e}") from e
        print(f"Travelling : {len(wp)} points de passage, altitudes {[round(p[2]) for p in wp]} m")
    else:
        name, cx, cy, h, rad = choose_target(a)
        print(f"Cible : {name} | hauteur {h} m | est {cx} nord {cy} | rayon {rad} m")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    scene = bpy.context.scene
    if not a.no_facades:
        try:
            import facades
            vary = not a.no_variation
            if vary:
                try:
                    print(f"Variations par bâtiment : {facades.tag_buildings(scene.objects)} maillages marqués")
                except Exception as e:              # noqa: BLE001
                    vary = False
                    print("Variations par bâtiment ignorées :", repr(e))
            ok, ko = facades.apply(a.palette, gloss=bool(a.hdri), vary=vary)
            print(f"Façades procédurales : {len(ok)} matériaux, {len(ko)} en échec {ko[:3] if ko else ''}")
        except Exception as e:                      # noqa: BLE001
            print("Façades non appliquées :", repr(e))
    if not a.no_surfaces:
        try:
            import surfaces
            import water_depth
            shore = water_depth.load_meta(os.path.join(ROOT, "exports", f"{a.area}_water_shore.json"))
            if shore:
                shore["png_path"] = os.path.join(ROOT, "exports", shore["png"])
                shore = shore if os.path.exists(shore["png_path"]) else None
            print("Eau : " + ("dégradé de profondeur (carte de rivage)" if shore else "couleur unie (pas de carte de rivage : relancer .\\run.ps1 run)") + (", vagues fixes" if a.static_water else ", vagues animées"))
            ok, ko = surfaces.apply(gloss=bool(a.hdri), texture_dir=os.path.join(ROOT, "assets", "textures"), shore=shore, animate=not a.static_water)
            print(f"Surfaces procédurales : {len(ok)} matériaux, {len(ko)} en échec {ko[:3] if ko else ''}")
            if not a.no_variation:
                import ground_variation
                print(f"Variation du sol : {ground_variation.apply()} matériaux")
        except Exception as e:                      # noqa: BLE001
            print("Surfaces non appliquées :", repr(e))
    trees_json = os.path.join(ROOT, "exports", f"{a.area}_trees.json")
    if os.path.exists(trees_json):
        try:
            import vegetation
            planted, used = vegetation.apply(trees_json, os.path.join(ROOT, "assets", "polyhaven", "models"), scene)
            print(f"Végétation : {planted}, modèles Poly Haven : {used}")
        except Exception as e:                      # noqa: BLE001
            print("Végétation ignorée :", repr(e))
    if not a.no_models:
        try:
            import landmark_models
            import models
            placed, skipped = landmark_models.apply(os.path.join(ROOT, "assets", "models", "models.json"),
                                                    buildings_index.load_index(os.path.join(ROOT, "exports", f"{a.area}_buildings_index.json")),
                                                    os.path.join(ROOT, "assets", "models"),
                                                    extra_hide=models.parse_cli_pairs(a.hide_mesh), extra_opaque=models.parse_cli_pairs(a.opaque_mesh),
                                                    extra_flip=models.parse_cli_pairs(a.flip_mesh),
                                                    extra_material_from=models.parse_cli_map(a.material_from), fit_report=a.fit_report)
            if placed or skipped:
                print(f"Modèles 3D : {len(placed)} placé(s), {len(skipped)} ignoré(s) {skipped[:3] if skipped else ''}")
        except Exception as e:                      # noqa: BLE001
            print("Modèles 3D non placés :", repr(e))
    if not a.no_traffic:
        try:
            import traffic_scene
            traffic_scene.build(os.path.join(ROOT, "exports", f"{a.area}_traffic.json"), a.fps, per_km=a.cars_per_km)
        except Exception as e:                      # noqa: BLE001
            print("Circulation non ajoutée :", repr(e))
    if a.hdri:
        a.hdri = a.hdri if os.path.isabs(a.hdri) else os.path.join(ROOT, a.hdri)     # Blender ne résout pas les chemins relatifs depuis le dossier courant
        if not os.path.exists(a.hdri):
            raise SystemExit(f"HDRI introuvable : {a.hdri}")
    env_img = setup_world(scene, a.hdri, a.hdri_rotation)
    if not a.no_haze:
        try:
            import haze
            color = haze.image_horizon_color(env_img) if env_img is not None else haze.DEFAULT_COLOR
            n_h, ko_h = haze.apply(color, a.haze_near, a.haze_far)
            print(f"Brume : {n_h} matériaux, couleur d'horizon {tuple(round(c, 3) for c in color)}, {a.haze_near:.0f}-{a.haze_far:.0f} m, {len(ko_h)} en échec {ko_h[:3] if ko_h else ''}")
        except Exception as e:                      # noqa: BLE001
            print("Brume non appliquée :", repr(e))
    direction = hdri_sun(env_img) if env_img and not a.no_sun_align else None
    if direction:
        print(f"Soleil aligné sur le ciel HDRI : azimut {direction[0] - a.hdri_rotation:.0f}°, élévation {direction[1]:.0f}°")
    elif env_img and not a.no_sun_align:
        print("Aucun soleil net dans le HDRI : orientation fixe conservée.")
    setup_sun(scene, a.sun, direction, a.hdri_rotation)
    setup_look(scene, a.exposure)

    r = rad + a.margin
    n = dronepath.frames(a.duration, a.fps)
    if a.exposure_end is not None:
        try:                                                    # rampe d'exposition (images clés AgX) : le sol entre les tours est bien plus sombre que le ciel
            scene.view_settings.exposure = a.exposure
            scene.view_settings.keyframe_insert(data_path="exposure", frame=1)
            scene.view_settings.exposure = a.exposure_end
            scene.view_settings.keyframe_insert(data_path="exposure", frame=max(n, 2))
            print(f"Exposition animée : {a.exposure:+.1f} -> {a.exposure_end:+.1f}")
        except Exception as e:                      # noqa: BLE001
            print("Exposition animée non appliquée :", repr(e))
    if a.shot == "travelling":
        pts = dronepath.travelling(wp, n, ease=not a.no_ease)
        hits = dronepath.collisions(pts, index)
        if hits:
            print("ATTENTION : la trajectoire traverse", ", ".join(f"{nm} ({c:+.0f} m sous/sur le toit)" for nm, c in hits[:6]), "- monter l'altitude (@alt) ou décaler les points.")
    else:
        pts = dronepath.spiral_descent(cx, cy, h + a.top_over, a.end_height, r, r * 0.8, a.turns, n, a.start_deg)
        hits = dronepath.collisions(pts, buildings_index.load_index(os.path.join(ROOT, "exports", f"{a.area}_buildings_index.json")))
        print("ATTENTION : la spirale traverse " + ", ".join(f"{nm} ({c:+.0f} m)" for nm, c in hits[:6]) + " - changer --start-deg, --margin ou --end-height."
              if hits else "Trajectoire : aucune collision avec les bâtiments nommés.")

    cam_data = bpy.data.cameras.new("Drone")
    cam_data.lens = 24
    cam_data.clip_start, cam_data.clip_end = 1.0, 60000.0          # le sol s'étend sur 30 km pour atteindre l'horizon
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
        target.location = dronepath.look_ahead(pts, i, a.look_ahead, a.pitch) if a.shot == "travelling" else dronepath.look_target(p, cx, cy, min(a.aim_height, h) if a.aim_height > 0 else h, 2.0)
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
    if a.engine == "cycles":
        configure_cycles(scene, a.samples, a.texture_limit)
    out_dir = os.path.join(ROOT, "exports", "drone")
    os.makedirs(out_dir, exist_ok=True)
    scene.render.filepath = os.path.join(out_dir, "frame_")
    if a.preview:
        scene.frame_step = 20
    safe = "".join(c if c.isalnum() else "_" for c in name)[:40] or "scene"
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, f"{a.area}_{safe}.blend"))
    print(f"Scène enregistrée dans {out_dir} ({n} images, {dronepath.path_length(pts):.0f} m de trajectoire)")
    if a.still:
        scene.frame_set(max(1, min(a.still, n)))
        scene.render.filepath = os.path.join(out_dir, f"still_{a.still}.png")
        bpy.ops.render.render(write_still=True)
        print("Image :", scene.render.filepath)
    elif a.render or a.preview:
        import glob
        import re
        stale = [f for f in glob.glob(os.path.join(out_dir, "frame_*.png")) if (m := re.search(r"frame_(\d+)\.png$", f)) and int(m.group(1)) > n]
        for f in stale:                                         # anciennes images d'un rendu plus long : sinon ffmpeg les colle derrière la nouvelle séquence
            os.remove(f)
        if stale:
            print(f"Anciennes images supprimées (numéro > {n}) : {len(stale)}")
        bpy.ops.render.render(animation=True)


main()
