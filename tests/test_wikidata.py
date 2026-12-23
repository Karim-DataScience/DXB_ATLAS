import logic


def _b(qid, h=None, label="Tour"):
    x = {"item": {"value": f"http://www.wikidata.org/entity/{qid}"}, "itemLabel": {"value": label},
         "loc": {"value": "Point(55.27 25.19)"}}
    if h is not None:
        x["h"] = {"value": str(h)}
    return x


def test_query_asks_for_normalised_metres_not_raw_amount():
    q = logic.wikidata_query({"west": 55.2, "south": 25.1, "east": 55.3, "north": 25.2})
    assert "psn:P2048/wikibase:quantityAmount" in q and "wikibase:BestRank" in q
    assert "wdt:P2048" not in q
    assert "Point(55.2 25.1)" in q and "Point(55.3 25.2)" in q


def test_rows_are_deterministic_and_keep_largest_height():
    b = [_b("Q2"), _b("Q1", 250.5), _b("Q1", 258), _b("Q1")]
    rows = logic.wikidata_rows(b)
    assert rows == logic.wikidata_rows(list(reversed(b)))
    assert [r[0] for r in rows] == ["Q1", "Q2"]
    assert rows[0][4] == 258.0 and rows[1][4] is None
    assert rows[0][2:4] == (55.27, 25.19)
