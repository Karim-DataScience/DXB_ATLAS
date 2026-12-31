"""Textures de façade générées par ComfyUI (serveur local), appliquées comme les façades photo.

    python src\\comfy_textures.py models                      # modèles vus par ComfyUI
    python src\\comfy_textures.py gen --model X.safetensors --max 3
    python src\\comfy_textures.py prompts                     # textes à copier dans ComfyUI à la main
    python src\\comfy_textures.py use image.png --name "Il Primo" --floors 8 --width 24

Lancer ComfyUI avant (adresse par défaut http://127.0.0.1:8188). Sortie : labels/photo_facades/ (voir photo_textures.py).
Une texture générée est plausible, ce n'est pas la vraie façade. Elle ne remplace jamais une façade tirée d'une photo.
"""
import argparse
import csv
import io
import json
import random
import time
import zlib

import photo_textures as pt

FLOORS = 8                  # demandé dans le texte ; la valeur réelle est mesurée dans l'image produite
NEGATIVE = "sky, clouds, street, cars, people, trees, ground, perspective, vanishing point, text, watermark, blurry, illustration, painting, cartoon, 3d render"
STYLE_PROMPTS = {
    "mur_rideau": "glass curtain wall with thin aluminium mullions",
    "bandeaux": "continuous horizontal spandrel bands alternating with ribbon windows",
    "lames": "slender vertical fins between tall windows",
    "grille": "regular grid of large recessed windows",
    "balcons": "residential balconies with glass railings and shaded recessed doors",
    "pierre": "limestone cladding with deep small windows, arabesque details",
    "socle": "podium facade with wide glazing and stone piers",
}
COLOR_WORDS = {"blanc": "white", "creme": "cream", "beige": "beige", "sable": "sand", "brun": "brown", "gris_clair": "light grey", "gris": "grey",
               "anthracite": "dark grey", "noir": "black", "bleu": "blue", "bleu_fonce": "deep blue", "vert": "green", "turquoise": "teal",
               "bronze": "bronze", "dore": "golden", "argent": "silver"}


# Fichiers « checkpoint » qui ne fabriquent pas d'images (audio, 3D, détourage, vidéo)
NOT_IMAGE = ("ace_step", "ace-step", "hunyuan_3d", "hunyuan3d", "sam2", "sam3", "stable_audio", "stable-audio", "trellis", "svd", "ltx", "wan2")
NO_IMAGE_MODEL = ("Aucun modèle d'image dans ComfyUI. Télécharger sd_xl_base_1.0.safetensors (6,9 Go) dans ComfyUI\\models\\checkpoints, "
                  "puis relancer ComfyUI (voir docs/COMFY.md).")


def image_models(names):
    return [n for n in names if not any(k in n.lower() for k in NOT_IMAGE)]


def pick_model(names, wanted=None):
    """Modèle demandé (même hors liste connue), sinon le premier modèle d'image, SDXL d'abord."""
    if wanted:
        if wanted not in names:
            raise SystemExit(f"Modèle « {wanted} » inconnu de ComfyUI. Modèles d'image : {', '.join(image_models(names)) or 'aucun'}")
        if wanted not in image_models(names):
            raise SystemExit(f"« {wanted} » ne génère pas d'images.")
        return wanted
    usable = sorted(image_models(names), key=lambda n: "xl" not in n.lower())
    if not usable:
        raise SystemExit(NO_IMAGE_MODEL)
    return usable[0]


def prompt_for(row):
    """Texte d'après la fiche ; None si la fiche n'a pas de style."""
    style = (row.get("style") or "").strip()
    own = (row.get("description") or "").strip()
    if own:
        return f"architectural photograph of a building facade, {own}, straight front view, orthographic, facade fills the whole frame, even daylight, sharp, photorealistic"
    if style not in STYLE_PROMPTS:
        return None
    wall = COLOR_WORDS.get((row.get("couleur_facade") or "").strip(), "")
    glass = COLOR_WORDS.get((row.get("couleur_vitrage") or "").strip(), "")
    return (f"architectural photograph of a Dubai skyscraper facade, {STYLE_PROMPTS[style]}, {wall} cladding, {glass} glass, "
            f"exactly {FLOORS} identical floors, straight front view, orthographic, facade fills the whole frame, even daylight, sharp, photorealistic")


def workflow(model, prompt, seed, size, steps=28, cfg=6.0):
    """Graphe texte -> image au format API de ComfyUI (modèles « checkpoint » : SD 1.5, SDXL et dérivés)."""
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}
    return {"1": node("CheckpointLoaderSimple", ckpt_name=model),
            "2": node("CLIPTextEncode", text=prompt, clip=["1", 1]),
            "3": node("CLIPTextEncode", text=NEGATIVE, clip=["1", 1]),
            "4": node("EmptyLatentImage", width=size, height=size, batch_size=1),
            "5": node("KSampler", model=["1", 0], positive=["2", 0], negative=["3", 0], latent_image=["4", 0], seed=seed, steps=steps, cfg=cfg,
                      sampler_name="dpmpp_2m", scheduler="karras", denoise=1.0),
            "6": node("VAEDecode", samples=["5", 0], vae=["1", 2]),
            "7": node("SaveImage", images=["6", 0], filename_prefix="dxb_facade")}


def fill(template, prompt, seed):
    """Workflow personnel exporté au format API : remplace %PROMPT%, %NEGATIVE% et toute entrée seed / noise_seed."""
    text = json.dumps(template).replace("%PROMPT%", json.dumps(prompt)[1:-1]).replace("%NEGATIVE%", json.dumps(NEGATIVE)[1:-1])
    out = json.loads(text)
    for n in out.values():
        for key in ("seed", "noise_seed"):
            if key in n.get("inputs", {}):
                n["inputs"][key] = seed
    return out


def floor_period(img):
    """Hauteur d'un étage en pixels, par autocorrélation des arêtes horizontales ; None si aucune répétition nette."""
    import numpy as np
    g = np.asarray(img.convert("L"), np.float32)
    p = np.abs(np.diff(g, axis=0)).mean(axis=1)
    p -= p.mean()
    ac = np.correlate(p, p, "full")[len(p) - 1:] / np.arange(len(p), 0, -1)
    lo, hi = max(len(p) // 18, 2), len(p) // 6                     # entre 6 et 18 étages par image : hors de là, mesure non crédible
    peaks = [i for i in range(lo, hi + 1) if ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1]]
    best = max(peaks, key=lambda i: ac[i], default=None)
    return best if best is not None and ac[best] > 0.08 * ac[0] else None


def _seam(a):
    """Coupe l'axe 0 là où l'image ressemble le plus à son début, puis fond la jointure : le motif se répète sans miroir."""
    import numpy as np
    length = a.shape[0]
    band = max(length // 16, 2)
    cuts = range(int(length * 0.6), length - band + 1)
    cut = min(cuts, key=lambda w: float(np.abs(a[w:w + band] - a[:band]).mean()))
    out = a[:cut].copy()
    t = np.linspace(0, 1, band).reshape([band] + [1] * (a.ndim - 1))
    out[:band] = a[cut:cut + band] * (1 - t) + a[:band] * t
    return out


def tileable(img):
    """Image raccordable dans les deux sens (recadrée, donc un peu plus petite)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB"), np.float32)
    a = _seam(_seam(a).swapaxes(0, 1)).swapaxes(0, 1)
    return Image.fromarray(a.round().astype(np.uint8))


def save(root, bid, img, source, floors=None, width_m=None):
    """Écrit la texture et son échelle. Étages mesurés dans l'image (8 sinon). False si une façade photo existe déjà."""
    import os
    index = pt.load_index(root)
    if index.get(bid, {}).get("photo_id", "").startswith("mly/"):
        return False
    folder = os.path.join(root, pt.FOLDER)
    os.makedirs(folder, exist_ok=True)
    img = img.convert("RGB")
    period = img.height / floors if floors else floor_period(img) or img.height / FLOORS
    out = tileable(img)
    out.save(os.path.join(folder, bid + ".jpg"), quality=93)
    height_m = out.height / period * pt.FLOOR_M
    index[bid] = {"width_m": round(width_m or height_m * out.width / out.height, 1), "height_m": round(height_m, 1), "photo_id": source}
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    return True


def zimage_workflow(model, encoder, vae, prompt, seed, size):
    """Z-Image Turbo, réglages du modèle officiel ComfyUI (8 pas, CFG 1 : le texte négatif est sans effet)."""
    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}
    return {"1": node("UNETLoader", unet_name=model, weight_dtype="default"),
            "2": node("CLIPLoader", clip_name=encoder, type="lumina2", device="default"),
            "3": node("VAELoader", vae_name=vae),
            "4": node("ModelSamplingAuraFlow", model=["1", 0], shift=3.0),
            "5": node("CLIPTextEncode", text=prompt, clip=["2", 0]),
            "6": node("ConditioningZeroOut", conditioning=["5", 0]),
            "7": node("EmptySD3LatentImage", width=size, height=size, batch_size=1),
            "8": node("KSampler", model=["4", 0], positive=["5", 0], negative=["6", 0], latent_image=["7", 0], seed=seed, steps=8, cfg=1.0,
                      sampler_name="res_multistep", scheduler="simple", denoise=1.0),
            "9": node("VAEDecode", samples=["8", 0], vae=["3", 0]),
            "10": node("SaveImage", images=["9", 0], filename_prefix="dxb_facade")}


def find_zimage(comfy, wanted=None):
    """(modèle, encodeur, vae) si Z-Image Turbo et ses deux fichiers sont installés ; None sinon."""
    found = []
    for kind, field, key in (("UNETLoader", "unet_name", "z_image"), ("CLIPLoader", "clip_name", "qwen_3_4b"), ("VAELoader", "vae_name", "ae.")):
        names = comfy.choices(kind, field)
        hit = [n for n in names if (n == wanted if kind == "UNETLoader" and wanted else key in n.lower().split("\\")[-1])]
        if key == "ae.":
            hit = [n for n in names if n.lower().split("\\")[-1] == "ae.safetensors"]
        if not hit:
            return None
        found.append(hit[0])
    return tuple(found) if "z_image" in found[0].lower() else None


class Comfy:
    def __init__(self, url):
        import requests
        self.http, self.url = requests, url.rstrip("/")

    def _get(self, route, **kw):
        try:
            r = self.http.get(self.url + route, timeout=60, **kw)
        except self.http.ConnectionError:
            raise SystemExit(f"ComfyUI ne répond pas sur {self.url} : lance-le d'abord (ou --url)") from None
        r.raise_for_status()
        return r

    def choices(self, kind, field):
        """Liste des fichiers proposés par un noeud ; les deux formats de réponse de ComfyUI sont acceptés."""
        spec = self._get(f"/object_info/{kind}").json().get(kind, {}).get("input", {}).get("required", {}).get(field)
        if not spec:
            return []
        return spec[0] if isinstance(spec[0], list) else spec[1].get("options", [])

    def models(self):
        return self.choices("CheckpointLoaderSimple", "ckpt_name")

    def run(self, graph, timeout=900):
        from PIL import Image
        r = self.http.post(self.url + "/prompt", json={"prompt": graph}, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"workflow refusé : {r.text[:300]}")
        pid, start = r.json()["prompt_id"], time.time()
        while time.time() - start < timeout:
            hist = self._get(f"/history/{pid}").json().get(pid)
            if hist:
                for out in hist.get("outputs", {}).values():
                    for im in out.get("images", []):
                        data = self._get("/view", params={k: im.get(k, "") for k in ("filename", "subfolder", "type")}).content
                        return Image.open(io.BytesIO(data)).convert("RGB")
                raise RuntimeError(f"aucune image produite : {str(hist.get('status'))[:300]}")
            time.sleep(1)
        raise RuntimeError("délai dépassé")


def fiche_rows(root):
    import os
    with open(os.path.join(root, "labels", "fiches_tours.csv"), encoding="utf-8-sig") as f:
        rows = sorted(csv.DictReader(f, delimiter=";"), key=lambda r: float(r.get("distance_m") or 1e9))
    own = os.path.join(root, "labels", "formes.csv")          # description libre de la façade, tour par tour
    if os.path.exists(own):
        with open(own, encoding="utf-8-sig") as f:
            text = {r["id"]: r.get("description", "") for r in csv.DictReader(f, delimiter=";")}
        rows = [dict(r, description=text.get(r["id"], "")) for r in rows]
    return rows


def main(argv=None, root=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["models", "gen", "prompts", "use"])
    ap.add_argument("image", nargs="?")
    ap.add_argument("--url", default="http://127.0.0.1:8188")
    ap.add_argument("--model")
    ap.add_argument("--workflow", help="workflow exporté au format API contenant %%PROMPT%%")
    ap.add_argument("--name")
    ap.add_argument("--max", type=int, default=3)
    ap.add_argument("--size", type=int)
    ap.add_argument("--floors", type=int, help="étages visibles dans l'image (mesurés sinon)")
    ap.add_argument("--width", type=float, help="largeur en m (déduite sinon)")
    ap.add_argument("--redo", action="store_true", help="régénère les textures ComfyUI existantes (autre tirage)")
    args = ap.parse_args(argv)
    if root is None:
        from common import path
        root = path()
    if args.cmd == "models":
        comfy = Comfy(args.url)
        z = find_zimage(comfy)
        usable = ([z[0]] if z else []) + image_models(comfy.models())
        print("\n".join(usable) if usable else NO_IMAGE_MODEL)
        return
    rows = [r for r in fiche_rows(root) if r.get("nom") and (not args.name or args.name.lower() in r["nom"].lower())]
    if args.cmd == "prompts":
        for r in rows:
            if prompt_for(r):
                print(f"\n## {r['nom']}\n{prompt_for(r)}")
        print(f"\nNégatif : {NEGATIVE}")
        return
    if args.cmd == "use":
        from PIL import Image
        if not args.image or not args.name or len(rows) != 1:
            raise SystemExit(f"Il faut une image et --name désignant une seule tour ({len(rows)} trouvée(s))")
        ok = save(root, rows[0]["id"], Image.open(args.image), "comfyui/manuel", args.floors, args.width)
        print(f"{rows[0]['nom']} : {'texture appliquée' if ok else 'façade photo déjà présente, conservée'}")
        return
    comfy = Comfy(args.url)
    template = z = None
    if args.workflow:
        with open(args.workflow, encoding="utf-8") as f:
            template = json.load(f)
    else:
        z = find_zimage(comfy, args.model) if not args.model or "z_image" in args.model.lower() else None
        args.model = z[0] if z else pick_model(comfy.models(), args.model)
        print(f"Modèle : {args.model}")
    size = args.size or (1024 if z or "xl" in (args.model or "xl").lower() else 768)
    index, done = pt.load_index(root), 0
    for r in rows:
        prompt, old = prompt_for(r), index.get(r["id"], {}).get("photo_id", "")
        if done >= args.max:
            break
        if not prompt or old.startswith("mly/") or (old and not args.redo):
            continue
        seed = random.randrange(2**31) if args.redo else zlib.crc32(r["id"].encode())
        if template:
            graph = fill(template, prompt, seed)
        else:
            graph = zimage_workflow(*z, prompt, seed, size) if z else workflow(args.model, prompt, seed, size)
        start = time.time()
        save(root, r["id"], comfy.run(graph), f"comfyui/{seed}")
        done += 1
        v = pt.load_index(root)[r["id"]]
        print(f"{r['nom']} : {time.time() - start:.0f} s, motif de {v['width_m']:g} x {v['height_m']:g} m")
    print(f"{done} texture(s) dans {pt.FOLDER}")


if __name__ == "__main__":
    main()
