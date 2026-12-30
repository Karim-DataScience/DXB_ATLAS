"""Fiches des tours : hauteur vérifiée, style de façade et couleurs saisis à la main, bâtiment par bâtiment (labels/fiches_tours.csv).

    python src\\fiches.py                        # crée ou complète le CSV (bâtiments à moins de 1 km du Burj Khalifa)
    python src\\fiches.py --radius 2000          # élargit le rayon ; les lignes déjà remplies sont conservées
    python src\\fiches.py --check                # relit le CSV et signale les valeurs non reconnues

Entrée : exports/<zone>_towers.json, écrit par l'étape 14. Sans dépendance (importé aussi par Blender).
Un champ vide garde le comportement actuel. L'étape 14 applique la hauteur et range le bâtiment dans un maillage « fiche~style~mur~vitre ».
"""
import argparse
import csv
import io
import json
import math
import os
import re
import shutil
import zlib

from buildings_index import normalize

EARTH_R = 6378137.0
INFO = ["id", "nom", "distance_m", "classe", "hauteur_actuelle_m", "source_hauteur", "lien_photo", "lien_carte", "lien_recherche"]
SAISIE = ["hauteur_verifiee_m", "style", "couleur_facade", "couleur_vitrage", "note"]
COLUMNS = INFO + SAISIE
# bay = travée (m), floor = étage (m), u0/u1 et z0/z1 = part vitrée de la travée et de l'étage. Valeurs choisies à l'oeil, pas mesurées.
STYLES = {
    "mur_rideau": dict(bay=1.8, floor=3.6, u0=0.04, u1=0.96, z0=0.08, z1=0.92, wall="gris", glass="bleu"),      # presque tout en verre
    "bandeaux": dict(bay=3.0, floor=3.6, u0=0.02, u1=0.98, z0=0.20, z1=0.86, wall="blanc", glass="bleu_fonce"),    # lignes horizontales continues
    "lames": dict(bay=2.4, floor=3.6, u0=0.30, u1=1.0, z0=0.06, z1=0.96, wall="blanc", glass="bleu_fonce"),      # lignes verticales
    "grille": dict(bay=3.0, floor=3.4, u0=0.15, u1=0.85, z0=0.22, z1=0.80, wall="creme", glass="gris"),          # grandes fenêtres séparées
    "balcons": dict(bay=4.5, floor=3.3, u0=0.08, u1=0.92, z0=0.30, z1=0.95, wall="blanc", glass="anthracite"),   # résidentiel, loggias sombres
    "pierre": dict(bay=3.6, floor=3.5, u0=0.32, u1=0.68, z0=0.28, z1=0.76, wall="sable", glass="bronze"),        # murs pleins, petites fenêtres
    "socle": dict(bay=6.0, floor=4.5, u0=0.03, u1=0.97, z0=0.32, z1=0.70, wall="beige", glass="gris"),         # socles, centres commerciaux
}
# nom : (couleur d'un mur, couleur d'un vitrage), en RVB linéaire comme les noeuds Blender
COLORS = {
    "blanc": ((0.66, 0.65, 0.62), (0.35, 0.40, 0.43)), "creme": ((0.80, 0.72, 0.55), (0.25, 0.22, 0.15)),
    "beige": ((0.60, 0.46, 0.29), (0.18, 0.13, 0.07)), "sable": ((0.55, 0.37, 0.19), (0.16, 0.10, 0.05)),
    "brun": ((0.23, 0.12, 0.06), (0.08, 0.04, 0.02)), "gris_clair": ((0.55, 0.57, 0.58), (0.18, 0.21, 0.23)),
    "gris": ((0.27, 0.29, 0.31), (0.07, 0.09, 0.10)), "anthracite": ((0.07, 0.08, 0.09), (0.02, 0.025, 0.03)),
    "noir": ((0.02, 0.02, 0.02), (0.006, 0.007, 0.009)), "bleu": ((0.16, 0.27, 0.40), (0.045, 0.095, 0.14)),
    "bleu_fonce": ((0.04, 0.07, 0.13), (0.022, 0.038, 0.06)), "vert": ((0.12, 0.30, 0.22), (0.02, 0.09, 0.06)),
    "turquoise": ((0.08, 0.38, 0.40), (0.015, 0.13, 0.14)), "bronze": ((0.27, 0.15, 0.06), (0.09, 0.05, 0.02)),
    "dore": ((0.62, 0.40, 0.10), (0.26, 0.15, 0.03)), "argent": ((0.62, 0.65, 0.68), (0.20, 0.24, 0.28)),
}
PREFIX = "fiche~"


def _number(text):
    try:
        return float((text or "").strip().replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def rgb(text, glass=False):
    """Nom de couleur ou #RRGGBB (couleur d'écran) -> RVB linéaire ; None si non reconnu."""
    t = (text or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", t):
        return tuple(((int(t[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 if int(t[i:i + 2], 16) > 10 else int(t[i:i + 2], 16) / 255 / 12.92
                     for i in (1, 3, 5))
    name = normalize(t).replace(" ", "_")
    return COLORS[name][1 if glass else 0] if name in COLORS else None


def _hex(color):
    return "".join(f"{round(min(max(c, 0.0), 1.0) * 255):02x}" for c in color)          # linéaire sur 8 bits : suffisant pour ces teintes


def _unhex(text):
    return tuple(int(text[i:i + 2], 16) / 255 for i in (0, 2, 4))


def material_key(style, wall, glass):
    return f"{PREFIX}{style}~{_hex(wall)}~{_hex(glass)}"


def style_of_key(name):
    """Nom de matériau « fiche~style~mur~vitre[.001] » -> paramètres de façade ; None si ce n'est pas une fiche."""
    if not name.startswith(PREFIX):
        return None
    _, style, wall, glass = name.split(".")[0].split("~")
    d = {k: v for k, v in STYLES[style].items() if k not in ("wall", "glass")}
    return dict(d, base=_unhex(wall), glass=_unhex(glass), fixed=True, roofscape=style == "socle")


BLOCK_AREA = 2500.0        # m2 : emprise à partir de laquelle un bâtiment bas est un socle ou un centre commercial
BLOCK_TALL_AREA = 6000.0   # m2 : au-dessus de BLOCK_TALL_H, il faut une emprise bien plus large (sinon c'est une tour)
BLOCK_MIN_H, BLOCK_TALL_H = 8.0, 60.0
BLOCK_TONES = ("beige", "creme", "sable")
BLOCK_CLASSES = ("industriel", "villa_maison", "chantier", "religieux", "annexe")   # gardent leur style


def block_key(bid, cls, area, height):
    """Matériau d'un grand bloc (None sinon). La teinte dépend de l'identifiant : stable d'un export à l'autre."""
    if cls in BLOCK_CLASSES or height < BLOCK_MIN_H or area < (BLOCK_TALL_AREA if height > BLOCK_TALL_H else BLOCK_AREA):
        return None
    tone = BLOCK_TONES[zlib.crc32(str(bid).encode()) % len(BLOCK_TONES)]
    return material_key("socle", rgb(tone), rgb(STYLES["socle"]["glass"], True))


def area_m2(polys):
    """Aire des emprises en mètres [(extérieur, trous)], trous non déduits."""
    return sum(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(o, o[1:] + o[:1]))) / 2 for o, _ in polys)


def parse(rows, min_h=3.0, max_h=850.0):
    """Lignes du CSV -> ({id: {height, style, wall, glass}}, avertissements). Une valeur non reconnue est ignorée et signalée."""
    out, warns = {}, []
    for r in rows:
        bid = (r.get("id") or "").strip()
        if not bid:
            continue
        who = r.get("nom") or bid
        f = {}
        raw = (r.get("hauteur_verifiee_m") or "").strip()
        if raw:
            h = _number(raw)
            if h is not None and min_h <= h <= max_h:
                f["height"] = h
            else:
                warns.append(f"{who} : hauteur « {raw} » ignorée (attendu {min_h:g} à {max_h:g})")
        style = normalize(r.get("style")).replace(" ", "_")
        if style and style not in STYLES:
            warns.append(f"{who} : style « {r.get('style')} » inconnu (choix : {', '.join(STYLES)})")
            style = ""
        colors = {}
        for key, col, is_glass in (("wall", "couleur_facade", False), ("glass", "couleur_vitrage", True)):
            raw = (r.get(col) or "").strip()
            if raw:
                c = rgb(raw, is_glass)
                if c is None:
                    warns.append(f"{who} : couleur « {raw} » inconnue (choix : {', '.join(COLORS)}, ou #RRGGBB)")
                else:
                    colors[key] = c
        if style or colors:
            f["style"] = style or ("mur_rideau" if (r.get("classe") or "") == "tour" else "grille")
            f["wall"] = colors.get("wall", rgb(STYLES[f["style"]]["wall"]))
            f["glass"] = colors.get("glass", rgb(STYLES[f["style"]]["glass"], True))
        if f:
            out[bid] = f
    return out, warns


def apply_heights(rows, fiches):
    """rows de logic.export_rows : remplace hauteur et source des bâtiments ayant une hauteur vérifiée."""
    return [(r[0], r[1], fiches[r[0]]["height"], "fiche", *r[4:]) if "height" in fiches.get(r[0], {}) else r for r in rows]


def material_keys(fiches):
    return {i: material_key(f["style"], f["wall"], f["glass"]) for i, f in fiches.items() if "style" in f}


def read_csv(path):
    """CSV du tableur : UTF-8 (avec ou sans BOM) ou Windows-1252, séparateur ; ou , ou tabulation."""
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    head = text.split("\n", 1)[0]
    delim = max(";,\t", key=head.count)
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delim)
    if not reader.fieldnames or "id" not in reader.fieldnames:
        raise ValueError(f"{path} : colonne « id » absente")
    return list(reader)


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:          # BOM + ; : Excel français ouvre directement
        w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def candidates(data, center="Burj Khalifa", radius=1000.0, min_height=60.0):
    """Bâtiments du fichier <zone>_towers.json à `radius` m du centre et d'au moins `min_height` m, du plus haut au plus bas."""
    lon0, lat0 = data["center_lonlat"]
    want = normalize(center)
    hits = [b for b in data["buildings"] if normalize(b.get("name")) == want]
    if not hits:
        raise ValueError(f"centre « {center} » introuvable (nom exact attendu)")
    c = max(hits, key=lambda b: b["height_m"])
    out = []
    for b in data["buildings"]:
        d = math.hypot(b["east_m"] - c["east_m"], b["north_m"] - c["north_m"])
        if d > radius or b["height_m"] < min_height or b.get("modele_3d"):
            continue
        lon = lon0 + math.degrees(b["east_m"] / (EARTH_R * math.cos(math.radians(lat0))))
        lat = lat0 + math.degrees(b["north_m"] / EARTH_R)
        photo = str(b.get("photo_id") or "")
        name = (b.get("name") or "").replace('"', "")
        out.append({
            "id": b["id"], "nom": name, "distance_m": round(d), "classe": b.get("class", ""),
            "hauteur_actuelle_m": f"{b['height_m']:g}".replace(".", ","), "source_hauteur": b.get("height_source", ""),
            "lien_photo": f"https://www.mapillary.com/app/?pKey={photo[4:]}&focus=photo" if photo.startswith("mly/")
            else f"https://www.mapillary.com/app/?lat={lat:.6f}&lng={lon:.6f}&z=18",
            "lien_carte": f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=18/{lat:.6f}/{lon:.6f}",
            "lien_recherche": "https://www.google.com/search?q=" + "+".join(re.findall(r"\w+", name) + ["Dubai", "height"]) if name else "",
        })
    return sorted(out, key=lambda r: -_number(r["hauteur_actuelle_m"]))


def merge(old, new):
    """Nouvelle liste + saisies existantes. Une ligne remplie n'est jamais supprimée, même sortie du rayon."""
    kept = {r["id"]: r for r in old if any((r.get(k) or "").strip() for k in SAISIE)}
    out = [dict(r, **{k: kept.get(r["id"], {}).get(k) or "" for k in SAISIE}) for r in new]
    ids = {r["id"] for r in new}
    return out + [r for i, r in kept.items() if i not in ids]


def main():
    from common import load_config, path
    ap = argparse.ArgumentParser()
    ap.add_argument("--center", default="Burj Khalifa")
    ap.add_argument("--radius", type=float, default=1000.0)
    ap.add_argument("--min-height", type=float, default=60.0)
    ap.add_argument("--area")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    area = args.area or cfg["area"]
    out = path((cfg.get("export") or {}).get("fiches", "labels/fiches_tours.csv"))
    old = read_csv(out)
    if args.check:
        fiches, warns = parse(old)
        for w in warns:
            print("ATTENTION :", w)
        print(f"{len(old)} lignes, {sum('height' in f for f in fiches.values())} hauteurs, "
              f"{sum('style' in f for f in fiches.values())} façades, {len(warns)} avertissement(s)")
        return
    src = path("exports", f"{area}_towers.json")
    if not os.path.exists(src):
        raise SystemExit(f"{src} absent : lance d'abord  run_pipeline.py --area {area} --steps 14_export_3d")
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    rows = merge(old, candidates(data, args.center, args.radius, args.min_height))
    if old:
        shutil.copyfile(out, out + ".bak")
    try:
        write_csv(out, rows)
    except PermissionError:
        raise SystemExit(f"Impossible d'écrire {out} : ferme-le dans Excel puis relance.") from None
    named = sum(bool(r.get("nom")) for r in rows)
    print(f"{out} : {len(rows)} lignes ({named} nommées, {len(rows) - named} sans nom), rayon {args.radius:g} m, hauteur >= {args.min_height:g} m")


if __name__ == "__main__":
    main()
