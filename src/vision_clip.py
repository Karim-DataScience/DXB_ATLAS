"""Fonctions pures de la classification par photo (testables sans torch)."""
import numpy as np

from audit_score import wilson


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
    out = {"n": n, "accuracy": round(ok / n, 3), "accuracy_ci95": [round(lo, 3), round(hi, 3)],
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
