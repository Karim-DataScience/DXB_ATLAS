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
