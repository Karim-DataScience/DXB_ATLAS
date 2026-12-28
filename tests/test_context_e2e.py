"""Couronne de contexte de bout en bout : 03_build_db puis 14_export_3d sur de petits fichiers au format Overture."""
import os
import shutil
import subprocess
import sys

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_export_draws_the_context_ring(tmp_path):
    shutil.copytree(os.path.join(ROOT, "src"), tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("config.yaml", "pyproject.toml"):
        shutil.copy(os.path.join(ROOT, name), tmp_path / name)
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")

    def write(name, sql):
        out = (raw / f"{name}_downtown_bay.parquet").as_posix()
        con.execute(f"COPY ({sql}) TO '{out}' (FORMAT PARQUET)")

    def building(lon):
        return (f"SELECT 'b{lon}' AS id, {{'primary': 'x', 'common': MAP {{'en': 'x'}}}} AS names, NULL::VARCHAR AS class, NULL::VARCHAR AS subtype, "
                f"30.0::DOUBLE AS height, NULL::INTEGER AS num_floors, ST_MakeEnvelope({lon}, 25.195, {lon} + 0.0003, 25.1953) AS geometry")

    def road(lon):
        return (f"SELECT 'r{lon}' AS id, 'road' AS subtype, 'primary' AS class, "
                f"ST_GeomFromText('LINESTRING({lon} 25.195, {lon + 0.002} 25.195)') AS geometry")

    write("overture_building", building(55.2725))
    write("overture_segment", road(55.272))
    write("context_building", f"{building(55.2725)} UNION ALL {building(55.32)}")
    write("context_segment", road(55.32))
    con.close()
    env = {**os.environ, "ATLAS_AREA": "downtown_bay", "PYTHONIOENCODING": "utf-8"}
    log = ""
    for script in ("03_build_db.py", "14_export_3d.py"):
        res = subprocess.run([sys.executable, str(tmp_path / "src" / script)], env=env, capture_output=True, text=True, encoding="utf-8")
        assert res.returncode == 0, res.stderr[-800:]
        log += res.stdout + res.stderr
    assert "couronne de contexte" not in log
    assert "'roof_details': 1" in log
    assert "'context_buildings': 1" in log and "'context_road_segments': 1" in log
    assert (tmp_path / "exports" / "downtown_bay_trees.json").exists()
