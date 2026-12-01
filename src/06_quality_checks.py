"""Étape 5 : contrôles qualité des données. Statuts ok / warn / fail ; un 'fail' fait échouer l'étape (code 1).

Résultats : table data_quality (historique par run), reports/quality_latest.md.
"""
from common import RUN_ID, connect, load_config, now, path, step, table_exists


def ratio(a, b):
    return (a / b) if b else 0.0


def main():
    cfg = load_config()
    q = cfg["quality"]
    results = []

    def add(name, value, status, detail=""):
        results.append((RUN_ID, now(), name, float(value), status, detail))

    def level(value, warn, fail=None, higher_is_bad=True):
        if higher_is_bad:
            return "fail" if (fail is not None and value >= fail) else ("warn" if value >= warn else "ok")
        return "warn" if value < warn else "ok"

    with step("06_quality_checks") as rec:
        con = connect(cfg)
        if not table_exists(con, "buildings"):
            raise RuntimeError("Table buildings absente : lance 03_build_db.py")
        n = con.execute("SELECT count(*) FROM buildings").fetchone()[0]
        add("buildings_count", n, "fail" if n == 0 else "ok")
        if n:
            invalid = con.execute("SELECT count(*) FROM buildings WHERE NOT ST_IsValid(geom)").fetchone()[0]
            add("invalid_geometry_ratio", ratio(invalid, n),
                level(ratio(invalid, n), q["invalid_geom_warn"], q["invalid_geom_fail"]), f"{invalid} invalides")
            dup = n - con.execute("SELECT count(DISTINCT id) FROM buildings").fetchone()[0]
            add("duplicate_building_ids", dup, "fail" if dup else "ok")
            unk = con.execute("SELECT count(*) FROM buildings WHERE class = 'inconnu'").fetchone()[0]
            add("unknown_class_ratio", ratio(unk, n),
                level(ratio(unk, n), q["unknown_class_warn"], q["unknown_class_fail"]), f"{unk} 'inconnu'")
            hn = con.execute("SELECT count(*) FROM buildings WHERE height IS NULL").fetchone()[0]
            add("height_null_ratio", ratio(hn, n), level(ratio(hn, n), q["height_null_warn"]))
            ml = con.execute("SELECT count(*) FROM buildings WHERE class_method = 'ml_geometry'").fetchone()[0]
            add("ml_predicted_ratio", ratio(ml, n), level(ratio(ml, n), q.get("ml_share_warn", 0.30)),
                f"{ml} classés par ML (confiance < 0.5, à auditer)")
        roads = con.execute("SELECT count(*) FROM roads").fetchone()[0] if table_exists(con, "roads") else 0
        add("roads_count", roads, "fail" if roads == 0 else "ok")
        if table_exists(con, "photos"):
            p = con.execute("SELECT count(*) FROM photos").fetchone()[0]
            add("photos_count", p, "warn" if p == 0 else "ok", "aucune photo moissonnée" if p == 0 else "")
            if p and table_exists(con, "photo_building"):
                linked = con.execute("SELECT count(*) FROM photo_building").fetchone()[0]
                add("photo_link_ratio", ratio(linked, p), level(ratio(linked, p), q["photo_link_warn"], higher_is_bad=False))
                cov = con.execute("SELECT count(DISTINCT building_id) FROM photo_building").fetchone()[0]
                add("building_photo_coverage", ratio(cov, n),
                    level(ratio(cov, n), q.get("photo_coverage_warn", 0.05), higher_is_bad=False), f"{cov} bâtiments")
        if table_exists(con, "landmarks") and table_exists(con, "landmark_building"):
            lm = con.execute("SELECT count(*) FROM landmarks").fetchone()[0]
            ll = con.execute("SELECT count(*) FROM landmark_building").fetchone()[0]
            if lm:
                add("wikidata_link_ratio", ratio(ll, lm), level(ratio(ll, lm), q["wikidata_link_warn"], higher_is_bad=False))

        con.execute("""CREATE TABLE IF NOT EXISTS data_quality (run_id VARCHAR, ts VARCHAR, check_name VARCHAR,
                       value DOUBLE, status VARCHAR, detail VARCHAR)""")
        con.executemany("INSERT INTO data_quality VALUES (?,?,?,?,?,?)", results)
        con.close()

        lines = [f"# Contrôle qualité — run `{RUN_ID}` ({cfg['area']})", "", "| Contrôle | Valeur | Statut | Détail |",
                 "|---|---|---|---|"]
        icon = {"ok": "OK", "warn": "WARN", "fail": "FAIL"}
        for _, _, name, value, status, detail in results:
            lines.append(f"| {name} | {value:.3f} | {icon[status]} | {detail} |")
        with open(path("reports", "quality_latest.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        fails = [r for r in results if r[4] == "fail"]
        for r in results:
            if r[4] == "warn":
                rec["warnings"].append(f"qualité : {r[2]} = {r[3]:.3f} {r[5]}")
        rec["metrics"] = {"checks": len(results), "warn": sum(r[4] == "warn" for r in results), "fail": len(fails)}
        if fails:
            raise RuntimeError("Contrôles en échec : " + ", ".join(f"{r[2]}={r[3]:.3f}" for r in fails))


if __name__ == "__main__":
    main()
