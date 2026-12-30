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

FLOORS, WIDTH_M = 8, 28.0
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


def tileable(img, blend=0.10):
    """Raccord : miroir en largeur, fondu du bas avec le haut en hauteur."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB"), np.float32)
    band = max(int(a.shape[0] * blend), 1)
    body = a[:-band].copy()
    t = np.linspace(0, 1, band)[:, None, None]
    body[:band] = a[-band:] * (1 - t) + body[:band] * t
    half = np.asarray(Image.fromarray(body.astype(np.uint8)).resize((body.shape[1] // 2, body.shape[0])))
    return Image.fromarray(np.concatenate([half, half[:, ::-1]], axis=1))


def save(root, bid, img, width_m, floors, source):
    """Écrit la texture et l'index. Retourne False si une façade photo existe déjà (elle est gardée)."""
    import os
    index = pt.load_index(root)
    if index.get(bid, {}).get("photo_id", "").startswith("mly/"):
        return False
    folder = os.path.join(root, pt.FOLDER)
    os.makedirs(folder, exist_ok=True)
    tileable(img).save(os.path.join(folder, bid + ".jpg"), quality=93)
    index[bid] = {"width_m": float(width_m), "height_m": floors * pt.FLOOR_M, "photo_id": source}
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    return True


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

    def models(self):
        info = self._get("/object_info/CheckpointLoaderSimple").json()
        return info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]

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
        return sorted(csv.DictReader(f, delimiter=";"), key=lambda r: float(r.get("distance_m") or 1e9))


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
    ap.add_argument("--floors", type=int, default=FLOORS)
    ap.add_argument("--width", type=float, default=WIDTH_M)
    ap.add_argument("--redo", action="store_true", help="régénère les textures ComfyUI existantes (autre tirage)")
    args = ap.parse_args(argv)
    if root is None:
        from common import path
        root = path()
    if args.cmd == "models":
        usable = image_models(Comfy(args.url).models())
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
        ok = save(root, rows[0]["id"], Image.open(args.image), args.width, args.floors, "comfyui/manuel")
        print(f"{rows[0]['nom']} : {'texture appliquée' if ok else 'façade photo déjà présente, conservée'}")
        return
    comfy = Comfy(args.url)
    template = None
    if args.workflow:
        with open(args.workflow, encoding="utf-8") as f:
            template = json.load(f)
    else:
        args.model = pick_model(comfy.models(), args.model)
        print(f"Modèle : {args.model}")
    size = args.size or (1024 if "xl" in (args.model or "xl").lower() else 768)
    index, done = pt.load_index(root), 0
    for r in rows:
        prompt, old = prompt_for(r), index.get(r["id"], {}).get("photo_id", "")
        if done >= args.max:
            break
        if not prompt or old.startswith("mly/") or (old and not args.redo):
            continue
        seed = random.randrange(2**31) if args.redo else zlib.crc32(r["id"].encode())
        graph = fill(template, prompt, seed) if template else workflow(args.model, prompt, seed, size)
        start = time.time()
        save(root, r["id"], comfy.run(graph), WIDTH_M, FLOORS, f"comfyui/{seed}")
        done += 1
        print(f"{r['nom']} : {time.time() - start:.0f} s")
    print(f"{done} texture(s) dans {pt.FOLDER}")


if __name__ == "__main__":
    main()
