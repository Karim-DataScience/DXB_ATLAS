import palm


def test_palm_is_valid_detailed_and_deterministic():
    (tv, tt), (lv, lt) = palm.build(9.0, 1)
    assert max(map(max, tt)) < len(tv) and max(map(max, lt)) < len(lv)
    assert 500 < len(tt) + len(lt) < 2000
    assert min(z for *_, z in tv) == 0.0 and abs(max(z for *_, z in tv) - 9.0) < 1e-9
    assert max(z for *_, z in lv) < 13.0 and min(z for *_, z in lv) > 4.0
    assert palm.build(9.0, 1) == palm.build(9.0, 1) and palm.build(9.0, 1) != palm.build(9.0, 2)
