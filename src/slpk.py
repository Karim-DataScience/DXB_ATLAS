"""Lecture d'archives SLPK (I3S, couche de scène 3D ArcGIS) : JSON compressés, tampons d'attributs, inspection de structure.

Une SLPK est un zip : 3dSceneLayer.json.gz, nodes/<id>/3dNodeIndexDocument.json.gz, nodes/<id>/features/0.json.gz,
nodes/<id>/geometries/0.bin.gz, nodes/<id>/attributes/<clé>/0.bin.gz ...
"""
import gzip
import json
import struct
from collections import Counter

_TYPES = {"Int8": ("b", 1), "UInt8": ("B", 1), "Int16": ("h", 2), "UInt16": ("H", 2), "Int32": ("i", 4), "UInt32": ("I", 4),
          "Int64": ("q", 8), "UInt64": ("Q", 8), "Float32": ("f", 4), "Float64": ("d", 8), "OID": ("I", 4), "Oid32": ("I", 4)}


def gunzip_if_needed(raw):
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def read_member(zf, name):
    """Contenu décompressé de `name` (avec ou sans .gz), ou None."""
    names = zf.NameToInfo
    for cand in (name + ".gz", name):
        if cand in names:
            return gunzip_if_needed(zf.read(cand))
    return None


def read_json(zf, name):
    raw = read_member(zf, name)
    return None if raw is None else json.loads(raw.decode("utf-8"))


def parse_attribute(buf, info):
    """Valeurs d'un tampon d'attribut I3S (numérique ou chaîne). `info` : entrée d'attributeStorageInfo."""
    vt = (info.get("attributeValues") or info.get("objectIds") or {}).get("valueType")
    (count,) = struct.unpack_from("<I", buf, 0)
    if vt == "String":
        off = 8                                           # en-tête : nombre d'éléments, octets de valeurs
        counts = struct.unpack_from(f"<{count}I", buf, off)
        off += 4 * count
        out = []
        for c in counts:
            out.append(buf[off:off + c].split(b"\0")[0].decode("utf-8", "replace"))
            off += c
        return out
    fmt, size = _TYPES[vt]
    header = next((h for h in (4, 8) if h + count * size == len(buf)), 8 if size == 8 else 4)   # 8 : alignement des types 64 bits
    return list(struct.unpack_from(f"<{count}{fmt}", buf, header))


def node_ids(zf):
    return sorted({n.split("/")[1] for n in zf.namelist() if n.startswith("nodes/") and n.endswith("3dNodeIndexDocument.json.gz")})


def _trim(obj, depth=0):
    """Réduit un JSON pour l'inspection (listes longues tronquées)."""
    if isinstance(obj, dict):
        return {k: _trim(v, depth + 1) for k, v in list(obj.items())[:40]}
    if isinstance(obj, list):
        if len(obj) <= 12:                    # listes courtes (ex. boîte englobante à 6 valeurs) : conservées entières
            return [_trim(v, depth + 1) for v in obj]
        return [_trim(v, depth + 1) for v in obj[:4]] + [f"... ({len(obj)} éléments)"]
    return obj


def inspect_archive(zf, n_samples=3):
    """Résumé de structure destiné à être lu par un humain (ou envoyé pour diagnostic)."""
    names = zf.namelist()
    layer = read_json(zf, "3dSceneLayer.json") or {}
    infos = layer.get("attributeStorageInfo") or []
    fields = {f.get("name"): f for f in (layer.get("fields") or [])}
    ids = node_ids(zf)
    kinds = Counter()
    for n in names:
        parts = n.split("/")
        if parts[0] == "nodes" and len(parts) >= 4:
            kinds["/".join(["<nœud>"] + [p if not p.startswith("f_") else "<f_k>" for p in parts[2:-1]])] += 1
    out = {"archive_members": len(names), "nodes": len(ids), "member_kinds": dict(kinds),
           "layer": _trim({k: layer.get(k) for k in ("layerType", "name", "version", "spatialReference", "heightModelInfo",
                                                    "fullExtent", "store", "geometryDefinitions", "capabilities", "sublayers")
                           if k in layer}),
           "attribute_fields": [{"key": i.get("key"), "name": i.get("name"), "type": (i.get("attributeValues") or i.get("objectIds") or {}).get("valueType")}
                                for i in infos],
           "layer_fields": {k: v.get("type") for k, v in fields.items()}, "samples": []}
    shown = 0
    for nid in ids:
        node = read_json(zf, f"nodes/{nid}/3dNodeIndexDocument.json") or {}
        feats = read_json(zf, f"nodes/{nid}/features/0.json")
        has_attr = any(n.startswith(f"nodes/{nid}/attributes/") for n in names) if shown < n_samples else False
        if feats is None and not has_attr:
            continue
        sample = {"node": nid, "node_doc": _trim({k: node.get(k) for k in ("version", "obb", "mbs", "lodThreshold", "children",
                                                                          "featureData", "geometryData", "attributeData",
                                                                          "sharedResource") if k in node})}
        if feats:
            fd = feats.get("featureData") or feats.get("features") or []
            sample["features_keys"] = sorted(feats.keys())
            sample["features_head"] = _trim(fd[:3])
            sample["features_count"] = len(fd)
        attrs = {}
        for info in infos:
            raw = read_member(zf, f"nodes/{nid}/attributes/{info.get('key')}/0.bin")
            if raw is not None:
                try:
                    vals = parse_attribute(raw, info)
                    attrs[info.get("name")] = {"n": len(vals), "head": vals[:6]}
                except Exception as ex:  # noqa: BLE001
                    attrs[info.get("name")] = {"erreur": f"{type(ex).__name__}: {ex}"}
        sample["attributes_present"] = attrs
        out["samples"].append(sample)
        shown += 1
        if shown >= n_samples:
            break
    return out
