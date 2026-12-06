import logic


def wkt_square(lon, lat, d=0.0003):
    return f"POLYGON(({lon} {lat},{lon + d} {lat},{lon + d} {lat + d},{lon} {lat + d},{lon} {lat}))"


def setup(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")
    con.execute("CREATE TABLE dewa_roofs (fid BIGINT, lon DOUBLE, lat DOUBLE, z_rel DOUBLE, cz DOUBLE, area_m2 DOUBLE)")
    # 4 bâtiments à hauteur connue (toit = hauteur + 2 m), 1 inconnu (toit 52), 1 hauteur GBA (toit 32), 1 sans facette
    spec = [("k1", 20.0, "osm_overture", 22.0), ("k2", 30.0, "osm_overture", 32.0), ("k3", 40.0, "osm_overture", 42.0),
            ("k4", 60.0, "osm_overture", 62.0), ("u", None, None, 52.0), ("g", 10.0, "gba", 32.0), ("n", None, None, None)]
    for i, (bid, h, src, roof) in enumerate(spec):
        lon = 55.10 + i * 0.001
        con.execute("INSERT INTO buildings VALUES (?, ?, ?, ST_GeomFromText(?))", [bid, h, src, wkt_square(lon, 25.0)])
        if roof is not None:
            for j in (1, 2):
                con.execute("INSERT INTO dewa_roofs VALUES (?, ?, ?, ?, 0.0, 30.0)", [i * 10 + j, lon + 0.0001 * j, 25.0001 * 1, roof])


def test_dewa_heights_are_calibrated_against_known_and_replace_gba_only(con):
    setup(con)
    stats = logic.fill_heights_from_dewa(con, min_pairs=3, min_tol_lower=0.4)
    assert stats["calibrated"] and stats["known_pairs"] == 4 and stats["height_source"] == "dewa"
    assert abs(stats["calibration_slope"] - 1.0) < 1e-6 and abs(stats["calibration_intercept"] + 2.0) < 1e-6
    rows = {r[0]: r[1:] for r in con.execute("SELECT id, height, height_source FROM buildings").fetchall()}
    assert rows["u"] == (50.0, "dewa") and rows["g"] == (30.0, "dewa")           # inconnu rempli, GBA remplacée
    assert rows["k2"] == (30.0, "osm_overture") and rows["n"] == (None, None)    # connu intact, sans facette = sans hauteur
    assert stats["replaced_gba"] == 1 and stats["filled_null"] == 1 and stats["rmse_vs_known"] < 1e-6


def test_poor_calibration_leaves_height_untouched(con):
    setup(con)
    con.execute("UPDATE dewa_roofs SET z_rel = 100 - z_rel")                      # toits sans rapport avec les hauteurs connues
    stats = logic.fill_heights_from_dewa(con, min_pairs=3, min_tol_lower=0.4)
    assert not stats["calibrated"] and stats["height_source"] == "non appliquée"
    rows = {r[0]: r[1:] for r in con.execute("SELECT id, height, height_source FROM buildings").fetchall()}
    assert rows["u"] == (None, None) and rows["g"] == (10.0, "gba") and rows["k1"] == (20.0, "osm_overture")
    assert con.execute("SELECT height_dewa FROM buildings WHERE id = 'u'").fetchone()[0] is not None     # valeur brute gardée pour diagnostic
    assert stats["replaced_gba"] == 0 and stats["filled_null"] == 0


def test_best_estimator_is_chosen_by_r2_among_eight(con):
    setup(con)
    stats = logic.fill_heights_from_dewa(con, min_pairs=3, min_tol_lower=0.4)
    assert set(stats["r2_table"]) == {f"z_{r}_{a}" for r in ("rel", "abs") for a in ("p50", "p90", "p98", "max")}
    assert stats["best_estimator"] in stats["r2_table"] and stats["vs_known_by_bin"]


def test_outliers_do_not_veto_calibration(con):
    """Régression du bug v0.5.1 : 10 % de paires aberrantes ne doivent plus faire échouer l'étalonnage (OLS : pente 0,8, R2 0,65)."""
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")
    con.execute("CREATE TABLE dewa_roofs (fid BIGINT, lon DOUBLE, lat DOUBLE, z_rel DOUBLE, cz DOUBLE, area_m2 DOUBLE)")
    for i in range(40):
        h = 20.0 + 3 * i
        roof = h + 2 if i % 10 else h + 150                    # 4 bâtiments sur 40 : toit DEWA aberrant (+150 m)
        lon = 55.10 + i * 0.001
        con.execute("INSERT INTO buildings VALUES (?, ?, 'osm_overture', ST_GeomFromText(?))", [f"k{i}", h, wkt_square(lon, 25.0)])
        con.execute("INSERT INTO dewa_roofs VALUES (?, ?, ?, ?, 0.0, 30.0)", [i, lon + 0.0001, 25.0001, roof])
    stats = logic.fill_heights_from_dewa(con, min_pairs=30, min_tol_lower=0.6)
    assert stats["calibrated"] and 0.95 <= stats["calibration_slope"] <= 1.05 and abs(stats["calibration_intercept"] + 2) < 1.0
    assert stats["cv_tol"] >= 0.85 and stats["cv_gt50"] <= 0.15


def test_dewa_heights_ignored_by_classes_unless_enabled(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, height_source VARCHAR, raw_class VARCHAR, raw_subtype VARCHAR, "
                "num_floors INTEGER, area_m2 DOUBLE)")
    con.execute("INSERT INTO buildings VALUES ('a', 150, 'dewa', NULL, NULL, NULL, 2000), ('b', 150, 'osm_overture', NULL, NULL, NULL, 2000)")
    logic.classify_buildings(con)
    assert dict(con.execute("SELECT id, class FROM buildings").fetchall()) == {"a": "inconnu", "b": "tour"}
    logic.classify_buildings(con, use_dewa=True)
    assert dict(con.execute("SELECT id, class FROM buildings").fetchall()) == {"a": "tour", "b": "tour"}


def test_prism_estimators_beat_absolute_altitude_when_ground_varies(con):
    """Sol à des altitudes différentes : l'altitude absolue du toit n'est pas la hauteur, toit - base l'est (prismes DEWA)."""
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, height_source VARCHAR, geom GEOMETRY)")
    con.execute("CREATE TABLE dewa_roofs (fid BIGINT, lon DOUBLE, lat DOUBLE, z_rel DOUBLE, z_min DOUBLE, cz DOUBLE, area_m2 DOUBLE)")
    for i in range(40):
        h, ground = 20.0 + 3 * i, 15.0 * (i % 4)
        lon = 55.10 + i * 0.001
        con.execute("INSERT INTO buildings VALUES (?, ?, 'osm_overture', ST_GeomFromText(?))", [f"k{i}", h, wkt_square(lon, 25.0)])
        con.execute("INSERT INTO dewa_roofs VALUES (?, ?, ?, ?, ?, 0.0, 30.0)", [i, lon + 0.0001, 25.0001, ground + h, ground])
    stats = logic.fill_heights_from_dewa(con, min_pairs=30, min_tol_lower=0.6)
    assert stats["best_estimator"] in ("h_ent_max", "h_ent_p98", "h_span") and stats["calibrated"]
    assert stats["cv_tol"] == 1.0 and abs(stats["calibration_slope"] - 1.0) < 1e-6 and abs(stats["calibration_intercept"]) < 1e-6
    assert stats["tol_table"]["z_abs_max"]["cv_tol"] < 0.9               # l'altitude absolue seule se trompe


def test_known_heights_digest_detects_upstream_changes(con):
    con.execute("CREATE TABLE buildings (id VARCHAR, height DOUBLE, height_source VARCHAR)")
    con.execute("INSERT INTO buildings VALUES ('a', 100.0, 'osm_overture'), ('b', 20.0, 'osm_overture'), ('c', 55.0, 'dewa'), ('d', NULL, NULL)")
    n, d = logic.known_heights_digest(con)
    assert n == 2 and len(d) == 12 and logic.known_heights_digest(con) == (n, d)                  # stable d'un appel à l'autre
    con.execute("UPDATE buildings SET height = 12.0 WHERE id = 'c'")
    assert logic.known_heights_digest(con) == (n, d)                                              # une hauteur DEWA n'influence pas l'empreinte
    con.execute("UPDATE buildings SET height = 377.0 WHERE id = 'a'")
    assert logic.known_heights_digest(con)[1] != d                                                # une hauteur connue change -> l'empreinte change
