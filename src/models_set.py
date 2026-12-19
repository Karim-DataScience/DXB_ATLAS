"""Modifie `assets\\models\\models.json` sans l'éditer à la main (pas d'erreur de virgule, sauvegarde .bak, UTF-8 sans BOM).

  python src\\models_set.py fit=auto "Princess Tower" "Cayan Tower" "Emirates Crown"
  python src\\models_set.py rotation_deg=49.0 offset_m=[0.5,-0.5] "Emirates Crown"
  python src\\models_set.py fit=null "Cayan Tower"          # retire la clé
  python src\\models_set.py material_from=mesh_2:mesh_3 "Princess Tower"     # hide / opaque / flip : mesh_1,mesh_2

Chaque `clé=valeur` est lu comme du JSON (nombre, liste, "auto", null) ; ce qui n'est pas du JSON valide est pris comme texte. Les noms doivent exister dans le manifeste.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "assets", "models", "models.json")


def parse_assignment(text):
    key, sep, raw = text.partition("=")
    key = key.strip()
    if not sep or not key:
        raise ValueError(f"attendu clé=valeur, reçu : {text!r}")
    try:
        return key, json.loads(raw)
    except ValueError:
        pass
    if key in ("hide", "opaque", "flip"):                           # mesh_1,mesh_2 -> ["mesh_1", "mesh_2"] (évite les guillemets, pénibles dans PowerShell 5.1)
        return key, [x.strip() for x in raw.split(",") if x.strip()]
    if key == "material_from":                                      # mesh_2:mesh_3,mesh_5:mesh_3 -> {"mesh_2": "mesh_3", ...}
        pairs = [p.partition(":") for p in raw.split(",") if p.strip()]
        if not pairs or any(not a.strip() or not b.strip() for a, _, b in pairs):
            raise ValueError(f"material_from attend cible:source[,cible:source], reçu : {raw!r}")
        return key, {a.strip(): b.strip() for a, _, b in pairs}
    return key, raw


def set_keys(manifest, names, assignments):
    """Applique les affectations aux modèles nommés (valeur None = retirer la clé). Retourne (modifiés, introuvables) ; `manifest` est modifié en place."""
    done, missing = [], []
    index = {e.get("building"): e for e in manifest.get("models", [])}
    for name in names:
        e = index.get(name)
        if e is None:
            missing.append(name)
            continue
        for k, v in assignments.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        done.append(name)
    return done, missing


def main(argv):
    assigns = dict(parse_assignment(a) for a in argv if "=" in a and not a.startswith('"'))
    names = [a for a in argv if "=" not in a]
    if not assigns or not names:
        sys.exit(__doc__)
    with open(PATH, encoding="utf-8-sig") as f:
        manifest = json.load(f)
    done, missing = set_keys(manifest, names, assigns)
    if missing:
        sys.exit(f"Introuvable dans le manifeste (rien n'a été écrit) : {missing} ; présents : {[e.get('building') for e in manifest.get('models', [])]}")
    shutil.copy(PATH, PATH + ".bak")
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{len(done)} modèle(s) modifié(s) : {done} ; sauvegarde : {PATH}.bak")


if __name__ == "__main__":
    main(sys.argv[1:])
