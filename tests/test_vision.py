import numpy as np
import pytest

import vision_clip as vc


def test_class_logits_averages_prompts_per_class():
    L = np.array([[1.0, 3.0, 10.0]])               # 3 prompts : 2 pour la classe 0, 1 pour la classe 1
    out = vc.class_logits(L, owner=[0, 0, 1], n_classes=2)
    assert out.tolist() == [[2.0, 10.0]]


def test_softmax_rows_sum_to_one_and_keep_order():
    p = vc.softmax(np.array([[1.0, 2.0, 3.0], [0.0, 0.0, 0.0]]))
    assert np.allclose(p.sum(axis=1), 1.0) and p[0].argmax() == 2 and np.allclose(p[1], 1 / 3)


def test_aggregate_averages_photos():
    cls, proba, P = vc.aggregate([np.array([0.9, 0.1]), np.array([0.3, 0.7])], ["tour", "autre"])
    assert cls == "tour" and proba == pytest.approx(0.6) and P.sum() == pytest.approx(1.0)


def test_evaluate_accuracy_confusion_and_unsure_ignored():
    pred = {"a": ("tour", 0.9), "b": ("autre", 0.4), "c": ("tour", 0.8), "d": ("autre", 0.99)}
    labels = {"a": "tour", "b": "tour", "c": "tour", "d": "je_ne_sais_pas", "zzz": "tour"}
    m = vc.evaluate(pred, labels, accept=0.6)
    assert m["n"] == 3 and m["accuracy"] == pytest.approx(0.667, abs=1e-3)
    assert m["confusion_human_to_pred"] == {"tour": {"tour": 2, "autre": 1}}
    assert m["accuracy_when_confident"] == 1.0 and m["coverage_when_confident"] == pytest.approx(0.667, abs=1e-3)
    assert vc.evaluate({}, {"a": "tour"}) == {"n": 0}
