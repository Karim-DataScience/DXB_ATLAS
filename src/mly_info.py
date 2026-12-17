r"""Récupère la pose CALCULÉE (SfM) et les paramètres de caméra de photos Mapillary, les enregistre et les affiche.

  python src\mly_info.py 904099333769904 3649446588498999 1811817593504566 580591427654752

Sortie : data\media\mapillary\<id>.json (cache) + un résumé par photo : type de caméra, taille, paramètres, cap brut / cap calculé, rotation calculée.
NON TESTÉ (réseau + jeton). Sert à vérifier les conventions de pose sur TES photos avant de coder la projection complète.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import http, path  # noqa: E402

FIELDS = ("id,width,height,camera_type,camera_parameters,compass_angle,computed_compass_angle,geometry,computed_geometry,"
          "altitude,computed_altitude,computed_rotation,atomic_scale,sfm_cluster")


def fetch_info(pid, token, use_cache=True):
    """Champs de pose / caméra d'une photo (dict) ; cache data\\media\\mapillary\\<id>.json ; None si l'API refuse."""
    dest = path("data", "media", "mapillary", pid + ".json")
    if use_cache and os.path.exists(dest):
        try:
            with open(dest, encoding="utf-8") as f:
                d = json.load(f)
            if "camera_type" in d:
                return d
        except (OSError, ValueError):
            pass
    r = http().get(f"https://graph.mapillary.com/{pid}", params={"access_token": token, "fields": FIELDS}, timeout=30)
    if r.status_code != 200:
        return None
    d = r.json()
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return d


def main():
    token = os.environ.get("MAPILLARY_TOKEN", "")
    if not token or "xxxx" in token:
        sys.exit("MAPILLARY_TOKEN absent ou factice (.env).")
    ids = [a.split("/")[-1] for a in sys.argv[1:]]
    if not ids:
        sys.exit("Donne des identifiants de photos Mapillary.")
    for pid in ids:
        d = fetch_info(pid, token, use_cache=False)
        if d is None:
            print(pid, "erreur HTTP")
            continue
        cg = (d.get("computed_geometry") or {}).get("coordinates")
        g = (d.get("geometry") or {}).get("coordinates")
        print(f"{pid}: {d.get('camera_type')} {d.get('width')}x{d.get('height')} params={d.get('camera_parameters')}")
        print(f"   cap brut {d.get('compass_angle')} | cap calculé {d.get('computed_compass_angle')} | rotation calculée {d.get('computed_rotation')}")
        print(f"   position brute {g} | calculée {cg} | alt brute {d.get('altitude')} | calculée {d.get('computed_altitude')} | cluster {d.get('sfm_cluster', {}).get('id') if d.get('sfm_cluster') else None}")


if __name__ == "__main__":
    main()
