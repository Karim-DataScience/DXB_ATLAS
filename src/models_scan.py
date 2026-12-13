r"""Repère les modèles 3D déposés dans assets/models/<dossier>/ et propose leurs entrées de manifeste (rapprochement par nom avec l'index des bâtiments).

    python src\models_scan.py            # simulation : affiche ce qui serait ajouté
    python src\models_scan.py --write    # ajoute les correspondances sûres à assets/models/models.json (jamais d'écrasement)

Un modèle est rapproché si le nom de son dossier ou de son fichier .glb, nettoyé (casse, accents, « The », suffixes de lieu comme « - Dubai Marina »), est identique ou très proche
d'un nom de l'index. Les correspondances douteuses sont listées sans être ajoutées.
"""
import difflib
import json
import os
import re
import unicodedata

AUTO_SCORE = 0.92          # au-dessus : ajouté automatiquement ; entre SUGGEST_SCORE et AUTO_SCORE : suggestion seulement
SUGGEST_SCORE = 0.70
PLACE_SUFFIX = re.compile(r"\s*[-–_(]\s*(dubai\s*marina|dubai|dubai\s*3d\s*model|3d\s*model)\)?\s*$", re.I)


def clean_name(s):
    """Nom normalisé pour comparer : minuscules, sans accents ni « the », sans suffixe de lieu, sans ponctuation."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\.(glb|gltf)$", "", s)
    for _ in range(3):
        s = PLACE_SUFFIX.sub("", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"^the\s+", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def best_match(candidate, names):
    """(nom de l'index, score 0-1) ; (None, 0) si l'index est vide."""
    c = clean_name(candidate)
    best, score = None, 0.0
    for n in names:
        k = clean_name(n)
        r = 1.0 if k == c else difflib.SequenceMatcher(None, c, k).ratio()
        if re.findall(r"\d+", c) != re.findall(r"\d+", k):          # « Burj Residences 3 » et « 4 » se ressemblent à 94 % : des chiffres différents ne sont jamais une correspondance sûre
            r = min(r, 0.80)
        if r > score:
            best, score = n, r
    return best, score


def propose(listing, names, existing_buildings=()):
    """listing : {dossier: [fichiers .glb]}. Retourne (entrées à ajouter, lignes de rapport). Un bâtiment déjà au manifeste n'est pas ajouté une seconde fois."""
    have = {clean_name(b) for b in existing_buildings}
    new, report = [], []
    for folder in sorted(listing):
        files = sorted(listing[folder], key=lambda f: (f.lower() != "model.glb", f))
        if not files:
            report.append(f"- {folder} : aucun .glb")
            continue
        cands = [folder] + [f for f in files if f.lower() != "model.glb"]
        name, score = max((best_match(c, names) for c in cands), key=lambda t: t[1])
        if name is None or score < SUGGEST_SCORE:
            report.append(f"- {folder} : aucun bâtiment de l'index ne correspond (meilleur : {name!r}, {score:.2f})")
        elif clean_name(name) in have:
            report.append(f"- {folder} -> « {name} » : déjà au manifeste")
        elif score < AUTO_SCORE:
            report.append(f"- {folder} -> « {name} » ? ({score:.2f}) douteux : à vérifier puis à ajouter à la main")
        else:
            new.append({"building": name, "file": f"{folder}/{files[0]}", "rotation_deg": 0, "height_m": None, "offset_m": [0, 0]})
            have.add(clean_name(name))
            report.append(f"- {folder} -> « {name} » ({score:.2f}) ajouté")
    return new, report


def main():
    import sys

    from buildings_index import load_index
    from common import load_config, path
    root, man = path("assets", "models"), path("assets", "models", "models.json")
    listing = {d: [f for f in os.listdir(os.path.join(root, d)) if f.lower().endswith(".glb")]
               for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))}
    data = {"models": []}
    if os.path.exists(man):
        with open(man, encoding="utf-8-sig") as f:
            data = json.load(f)
    index = load_index(path("exports", f"{load_config()['area']}_buildings_index.json"))
    new, report = propose(listing, [b["name"] for b in index if b.get("name")], [m["building"] for m in data.get("models", [])])
    print(f"{len(listing)} dossier(s) de modèles, {len(index)} bâtiments nommés\n" + "\n".join(report))
    if "--write" in sys.argv and new:
        data.setdefault("models", []).extend(new)
        with open(man, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\n{len(new)} entrée(s) ajoutée(s) à {man}")
    elif new:
        print(f"\n{len(new)} entrée(s) seraient ajoutées : relancer avec --write")


if __name__ == "__main__":
    main()
