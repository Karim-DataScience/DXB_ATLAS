"""Classification des bâtiments par leur géométrie et leur voisinage (sans imagerie).

Fonctions pures (numpy / scipy / scikit-learn) pour rester testables hors base de données.
"""
import numpy as np

try:
    from sklearn.base import BaseEstimator, TransformerMixin
except ImportError:  # scikit-learn absent : seules les fonctions de features restent utilisables
    BaseEstimator = TransformerMixin = object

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


class DropConstant(BaseEstimator, TransformerMixin):
    """Retire les colonnes sans variation (ex. hauteur 100 % manquante) : scikit-learn >= 1.9 plante sur elles."""

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.keep_ = [j for j in range(X.shape[1]) if len(np.unique(X[~np.isnan(X[:, j]), j])) >= 2]
        return self

    def transform(self, X):
        return np.asarray(X, dtype=float)[:, self.keep_]


def _model():
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.pipeline import Pipeline
    return Pipeline([
        ("drop", DropConstant()),
        ("clf", HistGradientBoostingClassifier(max_iter=120, learning_rate=0.05, max_depth=4, min_samples_leaf=15,
                                               l2_regularization=1.0, class_weight="balanced", random_state=0)),
    ])


def train_eval(X, y, groups, n_splits=5):
    """Validation croisée SPATIALE (blocs entiers tenus à l'écart) : mesure honnête, sans fuite de voisinage."""
    from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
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
    labels = sorted(set(y.tolist()))
    p, r, f, sup = precision_recall_fscore_support(y, pred, labels=labels, zero_division=0)
    out["per_class"] = {lab: {"precision": round(float(p[i]), 3), "recall": round(float(r[i]), 3),
                              "f1": round(float(f[i]), 3), "support": int(sup[i])} for i, lab in enumerate(labels)}
    return out


def fit_predict(X, y, X_new):
    """Ajuste le modèle ; probabilités calibrées (sigmoïde) quand il y a assez d'exemples par classe."""
    from sklearn.calibration import CalibratedClassifierCV
    cv = int(min(3, np.unique(y, return_counts=True)[1].min()))
    m = CalibratedClassifierCV(_model(), method="sigmoid", cv=cv).fit(X, y) if cv >= 2 else _model().fit(X, y)
    proba = m.predict_proba(X_new)
    idx = proba.argmax(axis=1)
    return m, m.classes_[idx], proba.max(axis=1)


def load_geometry(con, crs):
    """(ids, X) : variables géométriques/voisinage (sans hauteur ni étages) de tous les bâtiments."""
    rows = con.execute(f"""
        WITH g AS (SELECT id, area_m2, ST_Transform(geom, 'EPSG:4326', '{crs}', always_xy := true) AS g FROM buildings)
        SELECT id, area_m2, ST_Perimeter(g), ST_XMax(g) - ST_XMin(g), ST_YMax(g) - ST_YMin(g),
               ST_X(ST_Centroid(g)), ST_Y(ST_Centroid(g)) FROM g""").fetchall()
    col = [[r[i] for r in rows] for i in range(7)]
    X = build_features(col[1], col[2], col[3], col[4], [None] * len(rows), [None] * len(rows), col[5], col[6])
    keep = [i for i, f in enumerate(FEATURES) if f not in ("height", "floors")]
    return col[0], X[:, keep]
