"""Audit humain : génère reports/audit_sample.html, un échantillon équilibré de bâtiments classés par ML, avec leur photo.

Tu choisis la vraie classe de chaque bâtiment, tu cliques sur « Exporter », puis :
    python src/audit_score.py <chemin\\vers\\audit_labels.csv>
Mesure l'exactitude RÉELLE du modèle (pas seulement sur les bâtiments tagués) et enregistre tes labels dans labels/human_labels.csv.
Les liens d'images Mapillary peuvent expirer : relancer `04_harvest_media.py --refresh` si elles ne s'affichent plus.
"""
import argparse
import html

from common import connect, load_config, path, step, table_exists

CLASSES = ["villa_maison", "immeuble_residentiel", "commercial_public", "industriel", "tour", "annexe",
           "religieux", "chantier", "autre", "je_ne_sais_pas"]

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Audit dxb-atlas</title>
<style>body{font-family:system-ui,sans-serif;margin:20px;background:#fafafa;color:#222}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}
.card{background:#fff;border:1px solid #ddd;border-radius:8px;padding:10px}
.card img{width:100%;height:220px;object-fit:cover;border-radius:6px;background:#eee}
.meta{font-size:13px;margin:6px 0;color:#555} select{width:100%;padding:6px}
button{padding:10px 18px;font-size:15px;margin:10px 0} .done{border-color:#2a9d4a}</style></head><body>
<h1>Audit : quelle est la vraie classe ?</h1>
<p>__N__ bâtiments. Pour chacun, choisis la classe visible sur la photo (« je_ne_sais_pas » si la photo ne permet pas de trancher).
Le modèle propose une classe mais ne te la montre pas dans le menu : ne te laisse pas influencer.</p>
<button onclick="exportCsv()">Exporter audit_labels.csv</button> <span id="count"></span>
<div class="grid">__CARDS__</div>
<script>
const opts = __OPTIONS__;
function upd(){const s=[...document.querySelectorAll('.card select')];
 s.forEach(x=>x.closest('.card').classList.toggle('done',x.value!==''));
 document.getElementById('count').textContent=s.filter(x=>x.value!=='').length+' / '+s.length+' renseignés';}
document.addEventListener('change',upd);upd();
function exportCsv(){const rows=[['building_id','ml_class','human_class']];
 document.querySelectorAll('.card').forEach(c=>rows.push([c.dataset.id,c.dataset.ml,c.querySelector('select').value]));
 const csv=rows.map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
 a.download='audit_labels.csv';a.click();}
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--method", default="ml_geometry", help="class_method à auditer")
    args = ap.parse_args()
    cfg = load_config()
    with step("09_audit_sample") as rec:
        con = connect(cfg)
        for t in ("buildings", "photo_building", "photos"):
            if not table_exists(con, t):
                raise RuntimeError(f"Table {t} absente : lance le pipeline complet d'abord")
        con.execute("SELECT setseed(0.42)")
        rows = con.execute("""
            WITH best AS (
              SELECT pb.building_id, p.url,
                     row_number() OVER (PARTITION BY pb.building_id ORDER BY pb.dist_m) AS rk
              FROM photo_building pb JOIN photos p ON p.id = pb.photo_id WHERE p.url IS NOT NULL),
            cand AS (
              SELECT b.id, b.class, b.confidence, best.url,
                     row_number() OVER (PARTITION BY b.class ORDER BY random()) AS rn
              FROM buildings b JOIN best ON best.building_id = b.id AND best.rk = 1
              WHERE b.class_method = ?)
            SELECT id, class, confidence, url FROM cand ORDER BY rn, class LIMIT ?""",
                           [args.method, args.n]).fetchall()
        con.close()
        if not rows:
            raise RuntimeError(f"Aucun bâtiment '{args.method}' avec photo à auditer")
        options = '<option value="">- choisir -</option>' + "".join(f'<option value="{c}">{c}</option>' for c in CLASSES)
        cards = "".join(
            f'<div class="card" data-id="{html.escape(i)}" data-ml="{html.escape(c)}">'
            f'<img src="{html.escape(u)}" loading="lazy" referrerpolicy="no-referrer" alt="photo">'
            f'<div class="meta">{html.escape(i)}</div><select>{options}</select></div>'
            for i, c, _conf, u in rows)
        out = path("reports", "audit_sample.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(PAGE.replace("__N__", str(len(rows))).replace("__CARDS__", cards)
                    .replace("__OPTIONS__", str(CLASSES)))
        rec["metrics"] = {"n": len(rows), "file": out}


if __name__ == "__main__":
    main()
