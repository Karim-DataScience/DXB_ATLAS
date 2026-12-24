"""Une valeur pseudo-aléatoire stable par bâtiment, à partir de la seule géométrie (les bâtiments d'une classe sont fusionnés dans un maillage).

Deux sommets à la même position (au cm) sont le même point : murs et toit d'un bâtiment forment un îlot. Deux bâtiments mitoyens qui partagent
des sommets forment un seul îlot, ce qui est sans gravité pour une teinte.
"""
import numpy as np


def island_values(positions, faces_flat, face_sizes):
    """positions (n, 3), faces_flat : indices de sommets à la suite, face_sizes : sommets par face -> (n,) valeurs dans [0, 1[."""
    _, point = np.unique(np.round(np.asarray(positions, np.float64) * 100).astype(np.int64), axis=0, return_inverse=True)
    point = point.reshape(-1)
    corner = point[np.asarray(faces_flat)]
    face = np.repeat(np.arange(len(face_sizes)), face_sizes)
    label = np.arange(point.max() + 1, dtype=np.int64)
    while True:
        low = np.full(len(face_sizes), len(label), np.int64)
        np.minimum.at(low, face, label[corner])
        new = label.copy()
        np.minimum.at(new, corner, low[face])
        new = new[new]
        if np.array_equal(new, label):
            break
        label = new
    return ((label[point] * 2654435761) % (1 << 32)).astype(np.float64) / (1 << 32)
