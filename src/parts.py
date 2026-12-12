"""Parties de bâtiment (Overture building_part, issues surtout d'OSM building:part) : choix des volumes à dessiner à la place de l'emprise unique
(podium + tour...). Fonctions pures, testées hors ligne. Règle de prudence : au moindre doute (couverture faible, hauteur incohérente) on garde le LoD1."""
import mesh3d

MIN_COVERAGE = 0.7        # part de l'emprise du bâtiment couverte par les parties (avec hauteur) : en dessous, des trous apparaîtraient
HEIGHT_TOL = 0.25         # écart relatif toléré entre le sommet des parties et la hauteur connue du bâtiment
MIN_SPAN = 1.0            # m : une partie plus mince est ignorée (bruit)


def prepare(rows, lon0, lat0, max_h=600.0):
    """rows : (id, hauteur, hauteur_min, GeoJSON). Retourne [(extérieur, trous, z0, z1)] ; parties sans hauteur ou sans géométrie ignorées."""
    out = []
    for _id, h, h0, gj in rows:
        if not isinstance(h, (int, float)) or h != h or h <= 0:
            continue
        z0 = float(h0) if isinstance(h0, (int, float)) and h0 == h0 and h0 > 0 else 0.0
        z1 = min(float(h), max_h)
        if z1 - z0 < MIN_SPAN:
            continue
        for outer, holes in mesh3d.polygons_from_geojson(gj, lon0, lat0):
            out.append((outer, holes, z0, z1))
    return out


def select(prepared, parent_h, parent_known, coverage):
    """(parties à dessiner ou None, raison). parent_known : la hauteur du bâtiment vient d'une donnée, pas de la valeur par défaut."""
    if not prepared:
        return None, "sans_hauteur"
    if coverage is None or coverage < MIN_COVERAGE:
        return None, "couverture"
    top = max(p[3] for p in prepared)
    if parent_known and parent_h > 0 and abs(top - parent_h) > HEIGHT_TOL * parent_h:
        return None, "hauteur_incoherente"
    return prepared, "ok"
