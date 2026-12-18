import pytest

import models_set as ms


def test_parse_assignment_reads_json_values_and_falls_back_to_text():
    assert ms.parse_assignment("fit=auto") == ("fit", "auto")
    assert ms.parse_assignment('fit="auto"') == ("fit", "auto")
    assert ms.parse_assignment("rotation_deg=49.5") == ("rotation_deg", 49.5)
    assert ms.parse_assignment("offset_m=[0.5,-0.5]") == ("offset_m", [0.5, -0.5])
    assert ms.parse_assignment("fit=null") == ("fit", None)
    with pytest.raises(ValueError):
        ms.parse_assignment("fit")


def test_set_keys_updates_named_models_removes_null_and_reports_missing():
    m = {"models": [{"building": "A", "file": "a", "fit": "auto"}, {"building": "B", "file": "b"}]}
    done, missing = ms.set_keys(m, ["A", "B", "C"], {"rotation_deg": 12.0, "fit": None})
    assert done == ["A", "B"] and missing == ["C"]
    assert m["models"][0] == {"building": "A", "file": "a", "rotation_deg": 12.0} and m["models"][1]["rotation_deg"] == 12.0
