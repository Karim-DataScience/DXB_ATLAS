r"""Diagnostic des modèles 3D du manifeste : fichier présent ? bâtiment trouvé dans l'index ? hauteur, échelle attendue.

    python src\check_models.py
"""
import models
from buildings_index import load_index
from common import load_config, path


def main():
    man = path("assets", "models", "models.json")
    try:
        with open(man, encoding="utf-8-sig") as f:
            entries, errs = models.load_manifest(f.read())
    except OSError:
        raise SystemExit(f"Pas de manifeste : {man}")
    index = load_index(path("exports", f"{load_config()['area']}_buildings_index.json"))
    print(f"{len(entries)} modèle(s) déclaré(s), {len(index)} bâtiments nommés dans l'index")
    for e in errs:
        print("  ERREUR manifeste :", e)
    for e in entries:
        f = path("assets", "models", e["file"])
        b = models.resolve_building(index, e["building"], exact_only=True)
        import os
        print(f"- {e['building']}")
        print(f"    fichier : {'OK' if os.path.exists(f) else 'INTROUVABLE'}  {f}" + (f"  ({os.path.getsize(f) / 1e6:.1f} Mo)" if os.path.exists(f) else ""))
        print("    index   : " + (f"{b['name']} | {b['height_m']} m | est {b['east_m']} m nord {b['north_m']} m | rayon {b['radius_m']} m" if b else "ABSENT (nom à corriger, voir python src\\find_building.py)"))


if __name__ == "__main__":
    main()
