"""Utilitaires partagés : config, connexion DuckDB (extension spatial)."""
import os
import yaml
import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def bbox(cfg=None):
    cfg = cfg or load_config()
    return cfg["areas"][cfg["area"]]


def path(*parts):
    p = os.path.join(ROOT, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def connect(cfg=None):
    cfg = cfg or load_config()
    con = duckdb.connect(path(cfg["db_path"]))
    con.execute("INSTALL spatial; LOAD spatial;")
    return con


def geom_from_parquet_expr(con, parquet_path, col="geometry"):
    """GeoParquet : selon la version de DuckDB la colonne arrive en GEOMETRY ou en WKB (BLOB)."""
    types = {r[0]: r[1] for r in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{parquet_path}')").fetchall()}
    return col if "GEOMETRY" in types.get(col, "").upper() else f"ST_GeomFromWKB({col})"
