import pytest

duckdb = pytest.importorskip("duckdb")


@pytest.fixture()
def con():
    c = duckdb.connect()
    c.execute("INSTALL spatial; LOAD spatial;")
    yield c
    c.close()
