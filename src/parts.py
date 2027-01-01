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


TOWER_MIN_TOP = 60.0      # m : en dessous, une partie haute à couverture faible est ignorée
TOWER_RATIO = 1.3         # la partie la plus haute doit dépasser la hauteur du bâtiment d'au moins 30 %
TOWER_MIN_COVERAGE = 0.05
SHAFT_MIN_H, SHAFT_MIN_COVERAGE, SHAFT_PODIUM = 150.0, 0.3, 24.0      # tour entière mappée en partie d'un socle plus large


def raise_towers(rows, parts_by):
    """Socle + tour : quand les parties (couverture faible) montent bien plus haut que le bâtiment, la hauteur connue est celle du socle.
    rows de logic.export_rows -> (rows avec la hauteur du sommet, {id: hauteur du socle (None si inconnue)})."""
    out, podium = [], {}
    for r in rows:
        cov, prow = parts_by.get(r[0], (None, []))
        tops = [p[1] for p in prow if isinstance(p[1], (int, float)) and p[1] == p[1]]
        h = r[2]
        base = h if isinstance(h, (int, float)) and h == h and h > 0 else None
        if (tops and cov is not None and TOWER_MIN_COVERAGE <= cov < MIN_COVERAGE and max(tops) >= TOWER_MIN_TOP
                and max(tops) > TOWER_RATIO * (base or 0)):
            podium[r[0]] = base
            r = (r[0], r[1], max(tops), "parties", *r[4:])
        elif (base and base >= SHAFT_MIN_H and cov is not None and SHAFT_MIN_COVERAGE <= cov < MIN_COVERAGE
              and any(isinstance(p[1], (int, float)) and p[1] >= 0.9 * base and not (p[2] and p[2] > 30) for p in prow)):
            podium[r[0]] = SHAFT_PODIUM          # l'emprise du bâtiment est celle du socle ; la monter à `base` donnait une tour obèse
        out.append(r)
    return out, podium


def on_podium(prepared, footprint, base, top):
    """Emprise jusqu'à `base`, puis les parties plus hautes, à partir du toit du socle. `top` (fiche) étire ou réduit les tours."""
    high = [p for p in prepared if p[3] > base + MIN_SPAN]
    if not high or top <= base + MIN_SPAN:
        return None
    k = (top - base) / (max(p[3] for p in high) - base)
    return [(o, hl, 0.0, base) for o, hl in footprint] + [(o, hl, base, base + (z1 - base) * k) for o, hl, _, z1 in high]


SPIRE_MAX_SIDE = 8.0      # m : une partie plus étroite que ça dans les deux directions, et haute, est une flèche ou un mât
SPIRE_MIN_TOP = 100.0     # m


def is_spire(outer, z1):
    """Flèche : sans fenêtres au rendu (les bandes d'étage la transforment en mât rayé)."""
    xs, ys = [p[0] for p in outer], [p[1] for p in outer]
    return z1 >= SPIRE_MIN_TOP and max(xs) - min(xs) < SPIRE_MAX_SIDE and max(ys) - min(ys) < SPIRE_MAX_SIDE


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
