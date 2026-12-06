"""Géométrie des SLPK I3S 1.6 (couche 3DObject, profil meshpyramids) : tampons binaires -> facettes (hauteur de toit, aire, position).

Chaque entité (ici : une facette de toit) occupe un intervalle de triangles `faceRange` d'un tampon de sommets non indexés.
Les positions sont en général relatives au centre du nœud (mbs) : détecté automatiquement.
"""
import math

import numpy as np

R = 6378137.0
_NP = {"UInt8": "u1", "Int8": "i1", "UInt16": "<u2", "Int16": "<i2", "UInt32": "<u4", "Int32": "<i4", "UInt64": "<u8",
       "Int64": "<i8", "Float32": "<f4", "Float64": "<f8"}


def parse_geometry(buf, schema):
    """Décode un tampon de géométrie selon store.defaultGeometrySchema. Retourne positions, identifiants, intervalles de triangles."""
    off, header = 0, {}
    for h in schema["header"]:
        dt = np.dtype(_NP[h["type"]])
        header[h["property"]] = int(np.frombuffer(buf, dt, 1, off)[0])
        off += dt.itemsize
    vc, fc = header["vertexCount"], header["featureCount"]
    arrays = {}
    for name in schema["ordering"]:
        a = schema["vertexAttributes"][name]
        dt, n = np.dtype(_NP[a["valueType"]]), a["valuesPerElement"]
        arrays[name] = np.frombuffer(buf, dt, vc * n, off).reshape(vc, n)
        off += vc * n * dt.itemsize
    feats = {}
    for name in schema.get("featureAttributeOrder", []):
        a = schema["featureAttributes"][name]
        dt, n = np.dtype(_NP[a["valueType"]]), a["valuesPerElement"]
        feats[name] = np.frombuffer(buf, dt, fc * n, off).reshape(fc, n)
        off += fc * n * dt.itemsize
    if off > len(buf):
        raise ValueError(f"tampon trop court : {off} octets attendus, {len(buf)} reçus")
    return {"vertex_count": vc, "feature_count": fc, "position": arrays["position"].astype(np.float64),
            "ids": feats["id"][:, 0].astype(np.int64), "face_range": feats["faceRange"].astype(np.int64)}


def facets(geom, center):
    """Une ligne par entité : (id, x, y, z_min, z_max, aire projetée, nb de triangles), x/y en EPSG:3857, z relatif au centre.

    Si les positions sont petites (< 1e5 m) elles sont relatives au centre du nœud : on ajoute le centre (x, y).
    """
    pos = geom["position"]
    xy = pos[:, :2] + (np.asarray(center[:2], dtype=float) if np.abs(pos[:, :2]).max() < 1e5 else 0.0)
    z = pos[:, 2]
    out = []
    for fid, (a, b) in zip(geom["ids"], geom["face_range"]):
        v0, v1 = int(a) * 3, (int(b) + 1) * 3
        p, zz = xy[v0:v1], z[v0:v1]
        if len(p) < 3:
            continue
        t = p[: len(p) // 3 * 3].reshape(-1, 3, 2)
        area = 0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])).sum()
        out.append((int(fid), float(p[:, 0].mean()), float(p[:, 1].mean()), float(zz.min()), float(zz.max()), float(area), len(t)))
    return out


def mesh_stats(geom):
    """Nature de la géométrie d'un tampon : part de l'aire de triangles tournés vers le haut (toits, nz > 0,7), verticaux (murs, |nz| < 0,3) et inclinés.

    Les x, y sont en EPSG:3857 (étirés d'environ 1/cos(latitude) = 1,10 à Dubaï) et z en mètres : les angles sont approximatifs, assez pour
    distinguer des murs de toits. Triangles non indexés (3 sommets consécutifs). Retourne aussi l'étendue verticale médiane par entité.
    """
    pos = geom["position"]
    n = len(pos) // 3 * 3
    t = pos[:n].reshape(-1, 3, 3)
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    ok = ln > 1e-9
    nz = np.abs(nrm[ok, 2] / ln[ok])
    area = ln[ok] / 2.0
    tot = float(area.sum()) or 1.0
    ext = []
    for a, b in geom["face_range"]:
        zz = pos[int(a) * 3:(int(b) + 1) * 3, 2]
        if len(zz):
            ext.append(float(zz.max() - zz.min()))
    return {"triangles": int(len(t)), "degenerate": int((~ok).sum()), "area_up": float(area[nz > 0.7].sum() / tot),
            "area_wall": float(area[nz < 0.3].sum() / tot), "area_slanted": float(area[(nz >= 0.3) & (nz <= 0.7)].sum() / tot),
            "entities": len(ext), "entity_z_extent_median": float(np.median(ext)) if ext else 0.0}


def merc_to_lonlat_arrays(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    return np.degrees(x / R), np.degrees(2.0 * np.arctan(np.exp(y / R)) - math.pi / 2.0)


def node_overlaps(mbs, area_center_xy, area_radius):
    """Le nœud (sphère englobante mbs = x, y, z, rayon en 3857) touche-t-il la zone ?"""
    return math.hypot(mbs[0] - area_center_xy[0], mbs[1] - area_center_xy[1]) <= mbs[3] + area_radius
