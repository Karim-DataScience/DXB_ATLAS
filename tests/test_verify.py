import importlib

verify = importlib.import_module("10_verify_mapillary")


def test_compare_counts_images_already_in_db():
    assert verify.compare({"a", "b", "c", "d"}, {"a", "b", "zzz"}) == (4, 2)
    assert verify.compare(set(), {"a"}) == (0, 0)
    assert verify.compare({"a"}, set()) == (1, 0)
