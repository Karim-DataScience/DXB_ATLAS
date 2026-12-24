"""Position du soleil dans un ciel HDRI équirectangulaire, pour que la lampe soleil et le ciel éclairent du même côté.

Convention Cycles/EEVEE : u = 0,5 - azimut / 360°, v = 0,5 + élévation / 180° ; azimut 0 = +X (est), 90 = +Y (nord).
Les lignes du tableau vont du BAS vers le haut, comme `image.pixels` de Blender.
"""
import math

import numpy as np


def sun_direction(rgb):
    """rgb (h, w, 3) -> (azimut°, élévation°) du centre des pixels les plus lumineux, ou None si le ciel n'a pas de soleil net."""
    lum = rgb[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    top = float(lum.max())
    if top <= 0 or top < 8.0 * float(np.median(lum)):
        return None
    rows, cols = np.nonzero(lum >= 0.5 * top)
    h, w = lum.shape
    az = 2 * np.pi * (0.5 - (cols + 0.5) / w)
    el = ((rows + 0.5) / h - 0.5) * np.pi
    weight = lum[rows, cols] * np.cos(el)
    x, y, z = (float((weight * c).sum()) for c in (np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)))
    return math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.hypot(x, y)))


def lamp_rotation(azimuth_deg, elevation_deg, sky_rotation_deg=0.0):
    """Angles d'Euler XYZ (radians) d'une lampe SUN. `sky_rotation_deg` : --hdri-rotation, qui tourne le ciel en sens inverse."""
    return math.radians(90.0 - elevation_deg), 0.0, math.radians(azimuth_deg - sky_rotation_deg + 90.0)
