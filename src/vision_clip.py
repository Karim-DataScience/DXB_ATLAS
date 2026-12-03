"""Fonctions pures de la classification par photo (testables sans torch)."""
import math
import re

import numpy as np

from audit_score import wilson

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def class_logits(logits_per_prompt, owner, n_classes):
    """(B, P) logits image/prompt -> (B, C) logits par classe (moyenne des prompts de chaque classe)."""
    L = np.asarray(logits_per_prompt, dtype=float)
    owner = np.asarray(owner)
    return np.stack([L[:, owner == j].mean(axis=1) for j in range(n_classes)], axis=1)


def softmax(x):
    x = np.asarray(x, dtype=float)
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def aggregate(prob_list, classes):
    """Plusieurs photos d'un même bâtiment -> (classe, probabilité moyenne, vecteur)."""
    P = np.mean(np.stack([np.asarray(p, dtype=float) for p in prob_list]), axis=0)
    i = int(P.argmax())
    return classes[i], float(P[i]), P


def binom_ge(k, n, p):
    """P(X >= k) pour X ~ Binomiale(n, p) (exact)."""
    return float(sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1)))


def mcnemar_exact(correct_a, correct_b):
    """Test de McNemar exact (bilatéral) pour deux méthodes évaluées sur les MÊMES bâtiments.

    Seuls comptent les bâtiments où une seule des deux méthodes a juste. Retourne (p, seulement_A, seulement_B).
    """
    only_a = sum(1 for a, b in zip(correct_a, correct_b) if a and not b)
    only_b = sum(1 for a, b in zip(correct_a, correct_b) if b and not a)
    n = only_a + only_b
    if n == 0:
        return 1.0, only_a, only_b
    k = min(only_a, only_b)
    p = min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)
    return float(p), only_a, only_b


def evaluate(pred, labels, accept=0.0):
    """pred : {id: (classe, proba)} ; labels : {id: classe humaine}. Exactitude + IC 95 % + confusion."""
    ids = [i for i in labels if i in pred and labels[i] not in ("", "je_ne_sais_pas")]
    n = len(ids)
    if n == 0:
        return {"n": 0}
    ok = sum(pred[i][0] == labels[i] for i in ids)
    lo, hi = wilson(ok, n)
    conf = {}
    for i in ids:
        conf.setdefault(labels[i], {}).setdefault(pred[i][0], 0)
        conf[labels[i]][pred[i][0]] += 1
    acc_ids = [i for i in ids if pred[i][1] >= accept]
    sizes = {c: sum(row.values()) for c, row in conf.items()}
    maj = max(sizes.values()) / n                       # exactitude d'un modèle qui répond toujours la classe majoritaire
    out = {"n": n, "accuracy": round(ok / n, 3), "accuracy_ci95": [round(lo, 3), round(hi, 3)],
           "majority_baseline": round(maj, 3), "p_vs_majority": round(binom_ge(ok, n, maj), 4),
           "recall_by_class": {c: {"n": sizes[c], "recall": round(conf[c].get(c, 0) / sizes[c], 3)} for c in sorted(conf)},
           "confusion_human_to_pred": conf}
    if acc_ids:
        k = sum(pred[i][0] == labels[i] for i in acc_ids)
        out["accuracy_when_confident"] = round(k / len(acc_ids), 3)
        out["coverage_when_confident"] = round(len(acc_ids) / n, 3)
    return out


def mean_embedding(embs):
    """Plusieurs photos d'un même bâtiment -> un vecteur unitaire."""
    v = np.mean(np.stack([np.asarray(e, dtype=float) for e in embs]), axis=0)
    return v / (np.linalg.norm(v) + 1e-9)


def _probe(C):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000, class_weight="balanced"))


def probe_cv(X, y, C=0.1, n_splits=5):
    """Sonde linéaire sur embeddings CLIP, prédictions par validation croisée STRATIFIÉE (jamais sur ses propres exemples)."""
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    y = np.asarray(y)
    k = int(min(n_splits, np.unique(y, return_counts=True)[1].min()))
    if k < 2:
        return None
    P = cross_val_predict(_probe(C), np.asarray(X), y, cv=StratifiedKFold(n_splits=k, shuffle=True, random_state=0),
                          method="predict_proba")
    classes = np.unique(y)
    return classes[P.argmax(axis=1)], P.max(axis=1)


def probe_fit_predict(X, y, X_new, C=0.1):
    m = _probe(C).fit(np.asarray(X), np.asarray(y))
    P = m.predict_proba(np.asarray(X_new))
    return m.classes_[P.argmax(axis=1)], P.max(axis=1)


def photo_weights(prob_list, nv):
    """Poids de chaque photo = probabilité que le bâtiment SOIT visible (1 - p(classe « non visible »))."""
    P = np.stack([np.asarray(p, dtype=float) for p in prob_list])
    return np.maximum(1.0 - P[:, nv], 0.02)


def aggregate_visible(prob_list, classes, nv):
    """Agrégation qui ignore les photos où le bâtiment n'est pas visible (arbres, route, véhicule...).

    nv : indice de la classe « non visible ». Une seule photo où le bâtiment est visible suffit ; il n'est déclaré
    « non visible » que si TOUTES les photos le cachent (visibilité maximale < 0.5).
    Retourne (classe, probabilité, vecteur complet).
    """
    P = np.stack([np.asarray(p, dtype=float) for p in prob_list])
    w = photo_weights(P, nv)
    vis = float(1.0 - P[:, nv].min())            # visibilité de la meilleure photo
    others = [i for i in range(len(classes)) if i != nv]
    Q = (w[:, None] * P[:, others]).sum(axis=0)
    Q = Q / max(Q.sum(), 1e-12)
    vec = np.zeros(len(classes))
    vec[others] = Q * vis
    vec[nv] = 1.0 - vis
    if vis < 0.5:
        return classes[nv], float(1.0 - vis), vec
    j = int(Q.argmax())
    return classes[others[j]], float(Q[j] * vis), vec


def weighted_mean_embedding(embs, weights):
    E = np.stack([np.asarray(e, dtype=float) for e in embs])
    v = (np.asarray(weights, dtype=float)[:, None] * E).sum(axis=0)
    return v / (np.linalg.norm(v) + 1e-9)


def _kfold(y, n_splits, seed):
    from sklearn.model_selection import StratifiedKFold
    k = int(min(n_splits, np.unique(y, return_counts=True)[1].min()))
    return None if k < 2 else StratifiedKFold(n_splits=k, shuffle=True, random_state=seed)


def stack_cv(X, y, extra, C1=0.1, C2=1.0, n_splits=5):
    """Empilement : (1) sonde sur embeddings -> probabilités hors-échantillon ; (2) régression sur [ces probabilités, extra
    (zero-shot + géométrie)]. Prédictions par validation croisée sur chaque niveau."""
    from sklearn.model_selection import cross_val_predict
    y = np.asarray(y)
    cv1, cv2 = _kfold(y, n_splits, 0), _kfold(y, n_splits, 1)
    if cv1 is None:
        return None
    P1 = cross_val_predict(_probe(C1), np.asarray(X), y, cv=cv1, method="predict_proba")
    F = np.hstack([P1, np.asarray(extra, dtype=float)])
    P2 = cross_val_predict(_probe(C2), F, y, cv=cv2, method="predict_proba")
    return np.unique(y)[P2.argmax(axis=1)], P2.max(axis=1)


def stack_fit_predict(X, y, extra, X_new, extra_new, C1=0.1, C2=1.0, n_splits=5):
    from sklearn.model_selection import cross_val_predict
    y = np.asarray(y)
    X = np.asarray(X)
    cv1 = _kfold(y, n_splits, 0)
    P1_oof = cross_val_predict(_probe(C1), X, y, cv=cv1, method="predict_proba")
    P1_new = _probe(C1).fit(X, y).predict_proba(np.asarray(X_new))
    m2 = _probe(C2).fit(np.hstack([P1_oof, np.asarray(extra, dtype=float)]), y)
    P2 = m2.predict_proba(np.hstack([P1_new, np.asarray(extra_new, dtype=float)]))
    return m2.classes_[P2.argmax(axis=1)], P2.max(axis=1)


def polygon_points(wkt):
    """Sommets (lon, lat) d'un WKT POLYGON / MULTIPOLYGON (les trous sont traités comme des sommets : sans effet sur l'étendue)."""
    nums = [float(x) for x in _NUM.findall(wkt)]
    return list(zip(nums[0::2], nums[1::2]))


def crop_box(cam_lon, cam_lat, heading, pts, fov=75.0, margin=0.2, min_width=0.25):
    """Fenêtre horizontale (x0, x1) de l'image, en fractions [0, 1], où se projette l'empreinte du bâtiment visé.

    Projection sténopé : x = 0.5 + tan(angle relatif au cap) / (2 tan(fov/2)). `fov` : champ horizontal supposé de la caméra
    (inconnu pour Mapillary : à régler). Retourne None si le bâtiment est hors champ. La hauteur n'est pas recadrée (les tours).
    """
    kx, ky = 111320.0 * math.cos(math.radians(cam_lat)), 110574.0
    t = 2.0 * math.tan(math.radians(fov / 2.0))
    xs = []
    for lon, lat in pts:
        dx, dy = (lon - cam_lon) * kx, (lat - cam_lat) * ky
        if dx == 0 and dy == 0:
            continue
        rel = (math.degrees(math.atan2(dx, dy)) - heading + 180.0) % 360.0 - 180.0
        if abs(rel) > 100.0:                      # sommet derrière la caméra
            continue
        rel = max(-89.0, min(89.0, rel))
        xs.append(0.5 + math.tan(math.radians(rel)) / t)
    if not xs:
        return None
    x0, x1 = min(xs), max(xs)
    if x1 <= 0.0 or x0 >= 1.0:
        return None
    x0, x1 = max(x0, 0.0), min(x1, 1.0)
    pad = margin * (x1 - x0)
    x0, x1 = x0 - pad, x1 + pad
    if x1 - x0 < min_width:
        c = (x0 + x1) / 2.0
        x0, x1 = c - min_width / 2.0, c + min_width / 2.0
    return round(max(x0, 0.0), 3), round(min(x1, 1.0), 3)
