"""Maths du motif de façade (fenêtres par étage), pures et testées hors Blender ; blender/facades.py en reproduit chaque formule en nœuds.

Pour un mur vertical de normale (nx, ny) : la coordonnée le long du mur est u = nx*y - ny*x : elle varie d'un mètre par mètre le long du mur
et ne change pas quand on s'en éloigne perpendiculairement, quelle que soit l'orientation du mur (pas besoin d'UV).
Un étage mesure `floor_h` m (nombre d'étages = hauteur / floor_h) ; une travée `bay_w` m.
"""
import math

FLOOR_H, BAY_W = 3.5, 3.2
U0, U1, Z0, Z1 = 0.18, 0.82, 0.25, 0.80                 # part de la travée et de l'étage occupée par la vitre
MEAN_COVERAGE = (U1 - U0) * (Z1 - Z0)                   # 0,352 : proportion moyenne de vitre sur une façade
FADE_NEAR, FADE_FAR = 500.0, 1500.0                     # m : au-delà, le motif se fond dans sa moyenne (moiré). À 24 mm / 1080p un pixel couvre ~0,23 m à 300 m :
                                                        # une fenêtre de 1,7 m reste nette bien au-delà de 150 m (réglage 150-350 de la 0.7.2 : tours lointaines lisses)


def fract(x):
    return x - math.floor(x)


def along_wall(nx, ny, x, y):
    return nx * y - ny * x


def window_mask(u, z, bay_w=BAY_W, floor_h=FLOOR_H, u0=U0, u1=U1, z0=Z0, z1=Z1):
    fu, fz = fract(u / bay_w), fract(z / floor_h)
    return 1.0 if (u0 < fu < u1 and z0 < fz < z1) else 0.0


def wall_factor(nz, thresh=0.5):
    """1 pour un mur (normale quasi horizontale), 0 pour un toit : le toit ne reçoit pas de fenêtres."""
    return 1.0 if abs(nz) < thresh else 0.0


def far_blend(mask, depth, near=FADE_NEAR, far=FADE_FAR, mean=MEAN_COVERAGE):
    f = min(max((depth - near) / (far - near), 0.0), 1.0)
    return mask + (mean - mask) * f


def facade_coverage(nx, ny, nz, x, y, z, depth=0.0, bay_w=BAY_W, floor_h=FLOOR_H):
    """Part de vitre au point (x, y, z) d'une surface de normale (nx, ny, nz) vue à `depth` mètres de la caméra."""
    return far_blend(window_mask(along_wall(nx, ny, x, y), z, bay_w, floor_h) * wall_factor(nz), depth)
