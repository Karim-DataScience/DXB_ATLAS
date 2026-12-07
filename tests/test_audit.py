import importlib

import pytest

audit = importlib.import_module("audit_score")


def test_wilson_interval_contains_estimate_and_narrows_with_n():
    lo1, hi1 = audit.wilson(8, 10)
    lo2, hi2 = audit.wilson(80, 100)
    assert lo1 < 0.8 < hi1 and lo2 < 0.8 < hi2
    assert (hi2 - lo2) < (hi1 - lo1)
    assert audit.wilson(0, 0) == (0.0, 0.0)


def test_wilson_bounds_are_valid_probabilities():
    lo, hi = audit.wilson(10, 10)
    assert 0.0 <= lo <= hi <= 1.0 + 1e-9
    assert hi == pytest.approx(1.0)


def test_find_audit_csv_returns_newest_first_and_ignores_missing_dirs(tmp_path):
    import os
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    old, new = a / "audit_labels.csv", b / "audit_labels (1).csv"
    old.write_text("x")
    new.write_text("x")
    os.utime(old, (1_000_000, 1_000_000))
    os.utime(new, (2_000_000, 2_000_000))
    (b / "autre.csv").write_text("x")
    found = audit.find_audit_csv([a, b, tmp_path / "inexistant"])
    assert found == [new, old]
    assert audit.find_audit_csv([tmp_path / "inexistant"]) == []


def test_audit_sample_pick_strategies():
    sample = importlib.import_module("09_audit_sample")
    cands = [(f"b{i}", "villa_maison" if i % 3 else "tour", i / 100, i * 7919 % 1000) for i in range(60)]
    unc = sample.pick(cands, 10, "uncertain")
    assert [c[0] for c in unc] == [f"b{i}" for i in range(10)]          # les moins sûrs d'abord
    mixed = sample.pick(cands, 10, "mixed")
    assert len(mixed) == 10 and len({c[0] for c in mixed}) == 10
    rnd = sample.pick(cands, 10, "random")
    assert {"villa_maison", "tour"} <= {c[1] for c in rnd}              # tirage stratifié par classe
    assert len(sample.pick(cands[:3], 10, "mixed")) == 3                 # moins de candidats que demandé
    assert sample.quoted(["a'b"]) == "'a''b'"


def test_count_new_detects_reimported_file():
    existing = {"a": {"human_class": "tour"}, "b": {"human_class": "autre"}}
    same = [{"building_id": "a", "human_class": "tour"}, {"building_id": "b", "human_class": "autre"}]
    assert audit.count_new(same, existing) == 0
    more = same + [{"building_id": "c", "human_class": "villa_maison"}, {"building_id": "a", "human_class": "immeuble_residentiel"}]
    assert audit.count_new(more, existing) == 3 - 1                    # c nouveau, a modifié (le doublon « a » inchangé compte 0)


def test_resolve_source_never_defaults_to_ml():
    rows = [{"building_id": "a", "human_class": "tour", "ml_class": "tour"}]
    assert audit.resolve_source(rows) == ("unknown", "source indéterminée")                              # v0.6.7 : retombait sur « ml »
    assert audit.resolve_source(rows, "vision")[0] == "vision"
    assert audit.resolve_source(rows, None, {"source": "vision"})[0] == "vision"
    assert audit.resolve_source(rows, None, {"source": "autre"})[0] == "unknown"
    assert audit.resolve_source([dict(rows[0], source="ml")], "vision")[0] == "ml"                       # la colonne du CSV l'emporte
    with pytest.raises(ValueError):
        audit.resolve_source([dict(rows[0], source="ml"), dict(rows[0], source="vision")])
