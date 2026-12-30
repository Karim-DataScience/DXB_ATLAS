"""Façades tirées de vraies photos Mapillary (CC BY-SA 4.0), bâtiment par bâtiment.

    python src\\photo_textures.py fetch --area downtown_bay --max 10   # choisit, télécharge, écrit exports/photo_tool/index.html
    (ouvrir la page, cliquer les 4 coins d'un pan de façade, saisir les étages, « Télécharger clicks.json »)
    python src\\photo_textures.py build "%USERPROFILE%\\Downloads\\clicks.json"

Sortie : labels/photo_facades/<id>.jpg (pan redressé), index.json (taille en mètres) et ATTRIBUTION.csv. L'étape 14 les applique.
Importé aussi par Blender : rien d'autre que la bibliothèque standard au niveau du module.
"""
import argparse
import csv
import io
import json
import math
import os

PREFIX = "photo~"
FLOOR_M = 3.5                     # hauteur d'étage supposée pour convertir les étages comptés en mètres
FOLDER = os.path.join("labels", "photo_facades")
API = "https://graph.mapillary.com/{}?fields=thumb_original_url,thumb_2048_url,creator,captured_at"


def material_key(bid, width_m, height_m):
    return f"{PREFIX}{bid}~{round(width_m * 100)}~{round(height_m * 100)}"


def parse_key(name):
    """Nom de matériau -> (id, largeur m, hauteur m) ; None sinon."""
    if not name.startswith(PREFIX):
        return None
    _, bid, w, h = name.split(".")[0].split("~")
    return bid, int(w) / 100, int(h) / 100


def load_index(root):
    """{id: {width_m, height_m}} des façades dont l'image existe."""
    path = os.path.join(root, FOLDER, "index.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {i: v for i, v in data.items() if os.path.exists(os.path.join(root, FOLDER, i + ".jpg"))}


def bearing_distance(lon, lat, tlon, tlat):
    dx = (tlon - lon) * 111320 * math.cos(math.radians(lat))
    dy = (tlat - lat) * 110950
    return math.degrees(math.atan2(dx, dy)) % 360, math.hypot(dx, dy)


def angle(a, b):
    return abs((a - b + 180) % 360 - 180)


def choose(photos, target, height, n=8):
    """photos : (id, lon, lat, cap, date_ms, pano). Vues orientées vers la cible, à bonne distance, réparties autour d'elle.
    Les panoramas passent d'abord : on peut y lever le regard vers le haut de la tour."""
    ideal = min(max(height * 0.8, 80.0), 250.0)
    scored = []
    for pid, lon, lat, cap, date, pano in photos:
        b, d = bearing_distance(lon, lat, *target)
        if not 40 <= d <= 350 or cap is None or (not pano and angle(b, cap) > 30):
            continue
        year = 1970 + int(date or 0) / 3.156e10
        score = abs(d - ideal) / ideal - (0.8 if pano else 0.0) - 0.05 * (year - 2018)
        scored.append((score, pid, b, d, cap, bool(pano), int(year)))
    out = []
    for s in sorted(scored):
        if all(angle(s[2], o[2]) > 25 for o in out):
            out.append(s)
        if len(out) == n:
            break
    return [dict(photo_id=p, bearing=b, distance=d, compass=c, pano=pano, year=y) for _, p, b, d, c, pano, y in out]


def pano_view(img, yaw, pitch, fov=80.0, size=1600):
    """Panorama équirectangulaire -> vue perspective. yaw = azimut relatif au centre de l'image, pitch vers le haut (degrés)."""
    import numpy as np
    from PIL import Image
    src = np.asarray(img.convert("RGB"))
    h, w = src.shape[:2]
    f = size / 2 / math.tan(math.radians(fov) / 2)
    x, y = np.meshgrid(np.arange(size) - size / 2 + 0.5, size / 2 - np.arange(size) - 0.5)
    z = np.full(x.shape, f)
    p, t = math.radians(pitch), math.radians(yaw)
    y, z = y * math.cos(p) + z * math.sin(p), -y * math.sin(p) + z * math.cos(p)
    x, z = x * math.cos(t) + z * math.sin(t), -x * math.sin(t) + z * math.cos(t)
    col = ((np.arctan2(x, z) / (2 * math.pi) + 0.5) * w).astype(int) % w
    row = np.clip(((0.5 - np.arctan2(y, np.hypot(x, z)) / math.pi) * h).astype(int), 0, h - 1)
    return Image.fromarray(src[row, col])


def rectify(img, corners, out_size):
    """Redresse le quadrilatère `corners` (haut-gauche, haut-droit, bas-droit, bas-gauche, en pixels) en rectangle."""
    import numpy as np
    from PIL import Image
    w, h = out_size
    rows, rhs = [], []
    for (x, y), (u, v) in zip([(0, 0), (w, 0), (w, h), (0, h)], corners):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        rhs += [u, v]
    coef = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    return img.convert("RGB").transform((w, h), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC)


PAGE = """<!doctype html><meta charset="utf-8"><title>Façades</title>
<style>body{font:14px sans-serif;margin:16px}canvas{max-width:100%;max-height:78vh;cursor:crosshair;display:block}section{margin-bottom:28px}input{width:4em}</style>
<h1>Cliquer 4 coins d'un pan de façade : haut-gauche, haut-droit, bas-droit, bas-gauche</h1>
<p>Prendre un pan net, sans arbre ni ciel, aligné sur des étages entiers (6 à 15). « Effacer » recommence.
<button onclick="save()">Télécharger clicks.json</button></p><div id="root"></div>
<script>
const DATA=__DATA__, picks={};
for(const t of DATA){const s=document.createElement('section');s.innerHTML='<h2></h2><select></select> étages <input type="number" value="10" min="1"> largeur en m <input type="number" value="20" min="1"> <button>Effacer</button> <span></span><canvas></canvas>';
s.querySelector('h2').textContent=t.name+' ('+Math.round(t.height)+' m)';
const [sel,fl,wd,btn,info,cv]=['select','input','input+input','button','span','canvas'].map((q,i)=>i==2?s.querySelectorAll('input')[1]:s.querySelector(q));
t.views.forEach((v,i)=>sel.add(new Option('photo '+(i+1)+' · '+Math.round(v.distance)+' m · '+v.year+(v.pano?' · pano':''),i)));
const im=new Image(),cx=cv.getContext('2d');let pts=[];
const draw=()=>{cv.width=im.width;cv.height=im.height;cx.drawImage(im,0,0);cx.strokeStyle=cx.fillStyle='#f0f';cx.lineWidth=im.width/400;cx.beginPath();
pts.forEach((p,i)=>i?cx.lineTo(...p):cx.moveTo(...p));if(pts.length==4)cx.closePath();cx.stroke();pts.forEach(p=>cx.fillRect(p[0]-4,p[1]-4,8,8));info.textContent=pts.length+'/4'};
const load=()=>{pts=[];delete picks[t.id];im.onload=draw;im.src=t.views[sel.value].file};
const keep=()=>{if(pts.length==4)picks[t.id]={photo_id:t.views[sel.value].photo_id,file:t.views[sel.value].file,corners:pts,floors:+fl.value,width_m:+wd.value}};
cv.onclick=e=>{if(pts.length==4)return;const r=cv.getBoundingClientRect();pts.push([(e.clientX-r.left)*cv.width/r.width,(e.clientY-r.top)*cv.height/r.height]);draw();keep()};
sel.onchange=load;fl.oninput=wd.oninput=keep;btn.onclick=load;load();document.getElementById('root').append(s)}
function save(){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(picks)],{type:'application/json'}));a.download='clicks.json';a.click()}
</script>"""


def fetch(args):
    import requests
    from common import connect, load_config, path
    from PIL import Image
    cfg = load_config()
    area = args.area or cfg["area"]
    token = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if not token:
        raise SystemExit("MAPILLARY_TOKEN absent (fichier .env, comme pour l'étape 04)")
    with open(path("labels", "fiches_tours.csv"), encoding="utf-8-sig") as f:
        ids = [r for r in csv.DictReader(f, delimiter=";") if r.get("nom")]
    with open(path("exports", f"{area}_towers.json"), encoding="utf-8") as f:
        towers = {t["id"]: t for t in json.load(f)["buildings"]}
    ids.sort(key=lambda r: float(r.get("distance_m") or 1e9))
    done = load_index(path())
    cfg["area"] = area
    con = connect(cfg)
    out = path("exports", "photo_tool")
    os.makedirs(out, exist_ok=True)
    data, credits = [], []
    for r in ids:
        bid = r["id"]
        if len(data) >= args.max or bid in done or bid not in towers or (args.name and args.name.lower() not in r["nom"].lower()):
            continue
        pos = con.execute("SELECT ST_X(ST_Centroid(geom)), ST_Y(ST_Centroid(geom)) FROM buildings WHERE id = ?", [bid]).fetchone()
        if not pos:
            continue
        lon, lat = pos
        near = con.execute("""SELECT id, lon, lat, compass_angle, captured_at, coalesce(is_pano, false) FROM photos
                              WHERE source = 'mapillary' AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ?""",
                           [lon - 0.0035, lon + 0.0035, lat - 0.0032, lat + 0.0032]).fetchall()
        views = []
        for v in choose(near, (lon, lat), towers[bid]["height_m"], args.views):
            number = v["photo_id"].split("/")[-1]
            name = f"{number}_{bid[:8]}.jpg"
            try:
                meta = requests.get(API.format(number), headers={"Authorization": f"OAuth {token}"}, timeout=30).json()
                url = meta.get("thumb_original_url") or meta.get("thumb_2048_url")
                img = Image.open(io.BytesIO(requests.get(url, timeout=90).content)).convert("RGB")
            except Exception as e:                  # noqa: BLE001  (photo retirée, réseau : on passe à la suivante)
                print(f"  {r['nom']} : photo {number} ignorée ({type(e).__name__})")
                continue
            if v["pano"]:
                pitch = math.degrees(math.atan2(towers[bid]["height_m"] * 0.35, v["distance"]))
                img = pano_view(img, v["bearing"] - v["compass"], pitch)
            img.thumbnail((1600, 1600))
            img.save(os.path.join(out, name), quality=92)
            views.append(dict(v, file=name))
            credits.append([v["photo_id"], (meta.get("creator") or {}).get("username", ""), bid])
        print(f"{r['nom']} : {len(views)} vues")
        if views:
            data.append(dict(id=bid, name=r["nom"], height=towers[bid]["height_m"], views=views))
    con.close()
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(PAGE.replace("__DATA__", json.dumps(data).replace("<", "\\u003c")))
    with open(os.path.join(out, "credits.json"), "w", encoding="utf-8") as f:
        json.dump(credits, f)
    if not data:
        raise SystemExit("Aucune vue téléchargée : voir les messages ci-dessus (jeton, réseau, --name).")
    print(f"Page à ouvrir : {os.path.join(out, 'index.html')}")


def build(args, root=None):
    from PIL import Image
    if root is None:
        from common import path
        root = path()
    tool, out = os.path.join(root, "exports", "photo_tool"), os.path.join(root, FOLDER)
    os.makedirs(out, exist_ok=True)
    with open(args.clicks, encoding="utf-8") as f:
        picks = json.load(f)
    index = load_index(root)
    for bid, p in picks.items():
        w_m, h_m = float(p["width_m"]), float(p["floors"]) * FLOOR_M
        if len(p["corners"]) != 4 or w_m <= 0 or h_m <= 0:
            print(f"{bid} : saisie incomplète, ignorée")
            continue
        scale = 1024 / max(w_m, h_m)
        img = Image.open(os.path.join(tool, os.path.basename(p["file"])))
        rectify(img, p["corners"], (round(w_m * scale), round(h_m * scale))).save(os.path.join(out, bid + ".jpg"), quality=93)
        index[bid] = {"width_m": w_m, "height_m": h_m, "photo_id": p["photo_id"]}
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    creators = {}
    if os.path.exists(os.path.join(tool, "credits.json")):
        with open(os.path.join(tool, "credits.json"), encoding="utf-8") as f:
            creators = {c[0]: c[1] for c in json.load(f)}
    with open(os.path.join(out, "ATTRIBUTION.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "photo_id", "auteur", "licence"])
        w.writerows([b, v["photo_id"], creators.get(v["photo_id"], ""), "CC BY-SA 4.0 (Mapillary)"] for b, v in index.items() if v["photo_id"].startswith("mly/"))
    print(f"{len(index)} façades photo dans {out}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--area")
    f.add_argument("--name")
    f.add_argument("--max", type=int, default=10)
    f.add_argument("--views", type=int, default=6)
    b = sub.add_parser("build")
    b.add_argument("clicks")
    args = ap.parse_args()
    (fetch if args.cmd == "fetch" else build)(args)


if __name__ == "__main__":
    main()
