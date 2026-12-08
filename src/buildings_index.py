"""Recherche de bâtiments par nom dans exports/<zone>_buildings_index.json (pur, sans base de données).

Utilisé par find_building.py et blender/drone_scene.py. La recherche ignore la casse, les accents et la ponctuation, et ne retient que les mots
distinctifs de la requête (« Time Place Dubai Marina » -> « time », « place »), parce que les noms OSM omettent souvent la ville et le quartier.
"""
import json
import os
import re
import unicodedata

GENERIC = {"dubai", "marina", "tower", "towers", "tour", "residence", "residences", "the", "de", "la", "le", "jbr", "jlt", "uae", "building", "bldg"}


def normalize(text):
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold()
    return re.sub(r"[^\w]+", " ", t).strip()


def query_tokens(query):
    toks = normalize(query).split()
    distinct = [t for t in toks if t not in GENERIC]
    return distinct or toks


def search(index, query, limit=10):
    """Bâtiments dont le nom contient tous les mots distinctifs de la requête, du plus haut au plus bas."""
    toks = query_tokens(query)
    if not toks:
        return []
    hits = [b for b in index if all(t in normalize(b.get("name", "")) for t in toks)]
    return sorted(hits, key=lambda b: -b.get("height_m", 0))[:limit]


def load_index(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["buildings"] if isinstance(data, dict) else data
