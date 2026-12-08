import labels_tool as lt


def src(*pairs):
    return [{"building_id": b, "human_class": c, "ml_class": "autre"} for b, c in pairs]


def test_demote_moves_only_matching_rows_and_keeps_real_human_overrides():
    human = [{"building_id": "a", "human_class": "tour", "ml_class": "x", "audited_at": "t"},
             {"building_id": "b", "human_class": "villa_maison", "ml_class": "x", "audited_at": "t"},
             {"building_id": "c", "human_class": "annexe", "ml_class": "x", "audited_at": "t"}]
    kept, ai, n = lt.demote(human, [], src(("a", "tour"), ("b", "chantier"), ("z", "tour")), "ia_a")      # b : classe différente -> reste humain
    assert n == 1 and [r["building_id"] for r in kept] == ["b", "c"] and [(r["building_id"], r["labeler"], r["label"]) for r in ai] == [("a", "ia_a", "tour")]


def test_import_ai_is_idempotent_per_building_and_labeler():
    ai, added, replaced = lt.import_ai([], src(("a", "tour"), ("b", "annexe")), "ia_a")
    assert (added, replaced, len(ai)) == (2, 0, 2)
    ai, added, replaced = lt.import_ai(ai, src(("a", "tour"), ("b", "villa_maison")), "ia_a")
    assert (added, replaced, len(ai)) == (0, 1, 2)                                                       # a identique, b modifié, pas de doublon
    ai, added, _ = lt.import_ai(ai, src(("a", "chantier")), "ia_b")
    assert added == 1 and len(ai) == 3


def test_consensus_needs_agreement_and_ignores_unsure():
    ai = []
    ai, _, _ = lt.import_ai(ai, src(("a", "tour"), ("b", "annexe"), ("c", "tour"), ("d", "je_ne_sais_pas")), "ia_a")
    ai, _, _ = lt.import_ai(ai, src(("a", "tour"), ("b", "villa_maison"), ("c", "je_ne_sais_pas"), ("d", "je_ne_sais_pas")), "ia_b")
    c = lt.consensus(ai, 2)
    assert set(c) == {"a"} and c["a"] == ("tour", ["ia_a", "ia_b"])
    assert set(lt.consensus(ai, 1)) == {"a", "c"}                    # b : égalité 1-1 exclue ; d : seulement « je ne sais pas »


def test_pairwise_agreement_and_kappa():
    ai, _, _ = lt.import_ai([], src(*[(str(i), "tour" if i < 5 else "annexe") for i in range(10)]), "ia_a")
    ai, _, _ = lt.import_ai(ai, src(*[(str(i), "tour" if i < 5 else "annexe") for i in range(10)]), "ia_b")
    n, po, kappa = lt.pairwise(ai)[("ia_a", "ia_b")]
    assert (n, po) == (10, 1.0) and abs(kappa - 1.0) < 1e-9
    ai, _, _ = lt.import_ai(ai, src(*[(str(i), "annexe" if i < 5 else "tour") for i in range(10)]), "ia_b")
    n, po, kappa = lt.pairwise(ai)[("ia_a", "ia_b")]
    assert po == 0.0 and kappa < 0                                    # désaccord total : kappa négatif


def test_status_text_mentions_counts_and_agreement():
    ai, _, _ = lt.import_ai([], src(("a", "tour"), ("b", "annexe")), "ia_a")
    ai, _, _ = lt.import_ai(ai, src(("a", "tour"), ("b", "annexe")), "ia_b")
    t = lt.status_text([{"building_id": "h", "human_class": "tour"}], ai)
    assert "humaines" in t and ": 1" in t and "ia_a / ia_b" in t and "Consensus" in t


def test_read_rows_detects_excel_semicolon_and_bom(tmp_path):
    p = tmp_path / "x.csv"
    p.write_bytes("\ufeffbuilding_id;ml_class;human_class;confidence\r\na;autre;tour;haute\r\n".encode("utf-8"))
    rows = lt.read_rows(str(p))
    assert rows == [{"building_id": "a", "ml_class": "autre", "human_class": "tour", "confidence": "haute"}]
    q = tmp_path / "y.csv"
    q.write_text('building_id,human_class\na,"tour, haut"\n', encoding="utf-8")
    assert lt.read_rows(str(q))[0]["human_class"] == "tour, haut"                    # virgule dans un champ entre guillemets : séparateur reste « , »
    assert lt.read_rows(str(tmp_path / "absent.csv")) == []


def test_rename_labeler_refuses_silent_merge():
    ai, _, _ = lt.import_ai([], src(("a", "tour"), ("b", "annexe")), "ia_a")
    out, n = lt.rename_labeler(ai, "ia_a", "ia_claude")
    assert n == 2 and {r["labeler"] for r in out} == {"ia_claude"}
    ai, _, _ = lt.import_ai(ai, src(("a", "chantier")), "ia_claude")
    import pytest
    with pytest.raises(ValueError):
        lt.rename_labeler(ai, "ia_a", "ia_claude")
