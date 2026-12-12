import logic


def test_parse_skips_comments_and_reports_bad_rows():
    lines = ["# corrections", "id,name,height_m,note", "", "fa065f2e,,517,CTBUH", ",Time Place,158.0,promoteur", ",Sans id valide,abc,x", ",,50,vide", "xx,,5000,trop haut",
             ",Virgule,300\u002c5,fr"]
    rows, errs = logic.parse_height_overrides(lines)
    assert rows[0] == ("fa065f2e", None, 517.0) and rows[1] == (None, "Time Place", 158.0)
    assert len(errs) == 4 and any("abc" in e for e in errs)
    assert logic.parse_height_overrides(["# rien"]) == ([], [])


def test_parse_accepts_comma_decimal_when_quoted():
    rows, _ = logic.parse_height_overrides(["id,name,height_m", 'a,,"300,5"'])
    assert rows == [("a", None, 300.5)]
