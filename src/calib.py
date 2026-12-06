"""Étalonnage ROBUSTE d'une hauteur estimée contre des hauteurs connues (fonctions pures, numpy seul, testées hors ligne).

Pourquoi : sur Dubai Marina, ~10 % des paires (OSM vs toit DEWA) sont aberrantes (étiquette OSM = hauteur d'un podium, toit DEWA
absent ou pris sur une tour voisine). Une régression des moindres carrés est tirée par ces points (pente 0,79, décalage +19 m, R2 0,65)
alors que la régression robuste donne pente ~0,98 et décalage ~-1,5 m. Le R2 n'est donc pas un bon juge ici : on juge sur la part
de bâtiments dont l'erreur reste dans une tolérance (max(5 m, 15 %)), mesurée en validation croisée, avec borne basse de Wilson.
"""
import math

import numpy as np


def ols_line(x, y):
    """Moindres carrés : (pente, ordonnée). Si x est constant : pente 0."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    xm, ym = x.mean(), y.mean()
    sxx = ((x - xm) ** 2).sum()
    if sxx <= 0:
        return 0.0, float(ym)
    slope = ((x - xm) * (y - ym)).sum() / sxx
    return float(slope), float(ym - slope * xm)


def theil_sen_line(x, y, max_points=400):
    """Droite de Theil-Sen (médiane des pentes de toutes les paires) : départ robuste (50 % d'aberrants tolérés, sans réglage).

    Au-delà de `max_points` points, sous-échantillon déterministe (graine fixe) pour borner le coût (~80 000 paires).
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) > max_points:
        idx = np.random.default_rng(0).choice(len(x), max_points, replace=False)
        x, y = x[idx], y[idx]
    i, j = np.triu_indices(len(x), 1)
    dx = x[j] - x[i]
    ok = np.abs(dx) > 1e-9
    if not ok.any():
        return ols_line(x, y)
    slope = float(np.median((y[j] - y[i])[ok] / dx[ok]))
    return slope, float(np.median(y - slope * x))


def huber_line(x, y, k=1.345, iters=200, tol=1e-9, min_scale=0.25):
    """Régression de Huber par moindres carrés repondérés itérés. Retourne (pente, ordonnée, échelle MAD brute du départ).

    Départ : Theil-Sen. Échelle FIXÉE une fois (MAD des résidus du départ, plancher `min_scale` en m) : la ré-estimer à chaque
    itération fait dériver l'ajustement (l'échelle gonfle, les aberrants reprennent du poids : constaté sur données synthétiques).
    À échelle fixe le problème est convexe et converge. Les résidus de plus de k x échelle perdent du poids.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    slope, icpt = theil_sen_line(x, y)
    r = y - (slope * x + icpt)
    mad = 1.4826 * float(np.median(np.abs(r - np.median(r))))
    s = k * max(mad, min_scale)
    for _ in range(iters):
        r = y - (slope * x + icpt)
        w = np.minimum(1.0, s / np.maximum(np.abs(r), 1e-12))
        sw = w.sum()
        xm, ym = (w * x).sum() / sw, (w * y).sum() / sw
        sxx = (w * (x - xm) ** 2).sum()
        if sxx <= 0:
            break
        ns = float((w * (x - xm) * (y - ym)).sum() / sxx)
        ni = float(ym - ns * xm)
        done = abs(ns - slope) < tol and abs(ni - icpt) < tol
        slope, icpt = ns, ni
        if done:
            break
    return float(slope), float(icpt), mad


def within_tol(err, ref, abs_tol=5.0, rel_tol=0.15):
    """Part des erreurs dans la tolérance max(abs_tol, rel_tol x référence)."""
    err, ref = np.abs(np.asarray(err, float)), np.asarray(ref, float)
    return float((err <= np.maximum(abs_tol, rel_tol * ref)).mean()) if err.size else 0.0


def wilson_lower(k, n, z=1.96):
    """Borne basse de l'intervalle de Wilson (95 %) d'une proportion k/n."""
    if n <= 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - h) / d)


def cv_predictions(x, y, folds=5, seed=0):
    """Prédictions hors échantillon d'une droite de Huber : plis tirés par une permutation à graine fixe (n < folds : un contre tous)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    f = min(folds, n)
    fold = np.random.default_rng(seed).permutation(n) % f
    out = np.empty(n)
    for i in range(f):
        te = fold == i
        s, c, _ = huber_line(x[~te], y[~te])
        out[te] = s * x[te] + c
    return out


def evaluate_estimator(x, known, abs_tol=5.0, rel_tol=0.15, folds=5, repeats=10):
    """Qualité d'un estimateur x de la hauteur connue : droite de Huber + mesures HORS ÉCHANTILLON.

    Déterministe : les paires sont triées (le résultat ne dépend pas de l'ordre des lignes renvoyé par la base : en v0.5.2 la part
    mesurée variait de 0,656 à 0,667 entre trois runs sur les mêmes données), et la validation croisée est répétée `repeats` fois
    avec des plis différents (graines fixes), puis moyennée.
    cv_tol : part des bâtiments dans la tolérance (moyenne), cv_tol_lower : borne basse de Wilson, cv_med_ae : erreur absolue médiane
    (moyenne), cv_gt50 : part des erreurs > 50 m. `identity_tol` : même mesure sans aucun étalonnage (x pris tel quel).
    """
    x, known = np.asarray(x, float), np.asarray(known, float)
    order = np.lexsort((x, known))
    x, known = x[order], known[order]
    n = len(known)
    slope, icpt, scale = huber_line(x, known)
    shares, meds, gt50 = [], [], []
    for seed in range(repeats):
        err = cv_predictions(x, known, folds, seed) - known
        shares.append(within_tol(err, known, abs_tol, rel_tol))
        meds.append(float(np.median(np.abs(err))))
        gt50.append(float((np.abs(err) > 50).mean()))
    share = float(np.mean(shares))
    return {"slope": slope, "intercept": icpt, "scale": scale, "cv_tol": share, "cv_tol_lower": wilson_lower(share * n, n),
            "cv_med_ae": float(np.mean(meds)), "cv_gt50": float(np.mean(gt50)), "cv_tol_spread": float(np.max(shares) - np.min(shares)),
            "identity_tol": within_tol(x - known, known, abs_tol, rel_tol)}


def pick_estimator(table):
    """Meilleur estimateur : plus grande part dans la tolérance (hors échantillon), puis plus petite erreur médiane."""
    return max(table, key=lambda c: (round(table[c]["cv_tol"], 6), -table[c]["cv_med_ae"]))


def pick_with_burden_of_proof(table, challenger_prefix="h_", min_gain=0.01):
    """Meilleur estimateur « de base » ; un challenger (préfixe `challenger_prefix`) ne le remplace que s'il gagne >= `min_gain` de part dans la
    tolérance. Évite qu'un ex æquo (au 6e chiffre) fasse passer un estimateur plus risqué : en v0.6.4, `h_ent_max` ex æquo avec `z_abs_max` sur
    les 369 paires connues a gonflé un bâtiment inconnu à 516 m."""
    base = {c: v for c, v in table.items() if not c.startswith(challenger_prefix)}
    chall = {c: v for c, v in table.items() if c.startswith(challenger_prefix)}
    best = pick_estimator(base)
    if chall:
        c = pick_estimator(chall)
        if table[c]["cv_tol"] >= table[best]["cv_tol"] + min_gain:
            best = c
    return best
