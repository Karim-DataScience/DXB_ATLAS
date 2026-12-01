"""Classification des bâtiments par leur géométrie et leur voisinage (sans imagerie).

Fonctions pures (numpy / scipy / scikit-learn) pour rester testables hors base de données.
"""
import numpy as np

FEATURES = ["log_area", "compactness", "aspect", "fill", "height", "floors",
            "n_nb_50", "n_nb_150", "nb_area_mean_50", "area_vs_150"]


def _nan(values):
    return np.array([np.nan if v is None else float(v) for v in values], dtype=float)


def build_features(area, perim, dx, dy, height, floors, cx, cy):
    """area/perim/dx/dy/cx/cy en mètres (UTM). height/floors peuvent contenir None."""
    from scipy.spatial import cKDTree
    area, perim, dx, dy = (np.asarray(a, dtype=float) for a in (area, perim, dx, dy))
    pts = np.column_stack([np.asarray(cx, dtype=float), np.asarray(cy, dtype=float)])
    tree = cKDTree(pts)

    def neigh(radius):
        n = np.zeros(len(pts))
        mean = np.zeros(len(pts))
        for i, idx in enumerate(tree.query_ball_point(pts, radius)):
            idx = [j for j in idx if j != i]
            n[i] = len(idx)
            mean[i] = area[idx].mean() if idx else 0.0
        return n, mean

    n50, mean50 = neigh(50)
    n150, mean150 = neigh(150)
    return np.column_stack([
        np.log1p(area),
        4 * np.pi * area / np.maximum(perim, 1e-6) ** 2,
        np.maximum(dx, dy) / np.maximum(np.minimum(dx, dy), 1.0),
        area / np.maximum(dx * dy, 1.0),
        _nan(height), _nan(floors),
        n50, n150, mean50, area / (mean150 + 1.0),
    ])


def _model():
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, class_weight="balanced", random_state=0)


def train_eval(X, y, groups, n_splits=5):
    """Validation croisée SPATIALE (blocs entiers tenus à l'écart) : mesure honnête, sans fuite de voisinage."""
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.model_selection import GroupKFold, cross_val_predict
    y = np.asarray(y)
    k = min(n_splits, len(set(groups)))
    out = {"n": int(len(y)), "classes": sorted(set(y.tolist())), "folds": int(k)}
    values, counts = np.unique(y, return_counts=True)
    out["baseline_accuracy"] = float(counts.max() / len(y))        # toujours prédire la classe majoritaire
    if k < 2:
        return out
    pred = cross_val_predict(_model(), X, y, cv=GroupKFold(n_splits=k), groups=groups)
    out["accuracy"] = float(accuracy_score(y, pred))
    out["macro_f1"] = float(f1_score(y, pred, average="macro"))
    return out


def fit_predict(X, y, X_new):
    m = _model().fit(X, y)
    proba = m.predict_proba(X_new)
    idx = proba.argmax(axis=1)
    return m, m.classes_[idx], proba.max(axis=1)
