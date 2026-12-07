"""Audit humain : génère reports/audit_sample.html, des bâtiments à étiqueter à partir de leurs photos (copies locales, sans lien périmé).

Raccourcis clavier : clique sur une carte, puis 1-9 = classe, 0 = « je_ne_sais_pas » ; la carte suivante s'active seule.
Ta progression est gardée dans le navigateur. Puis « Exporter » -> audit_labels.csv, puis :
    python src/audit_score.py        (retrouve seul le dernier audit_labels*.csv)

Stratégies (--strategy) : `random` (stratifié par classe prédite : mesure sans biais), `uncertain` (les moins sûrs : apprend le plus
vite), `mixed` (moitié-moitié, défaut). Source (--source) : `vision` (défaut) ou `ml` (prédictions géométriques).
Les bâtiments déjà étiquetés sont exclus. Chaque étiquette ajoutée améliore la sonde de 11_vision_classify.
"""
import argparse
import html
import json
import os

from common import connect, load_config, now, path, step, table_exists

CLASSES = ["villa_maison", "immeuble_residentiel", "commercial_public", "industriel", "tour", "annexe",
           "religieux", "chantier", "autre", "je_ne_sais_pas"]

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Audit dxb-atlas</title>
<style>body{font-family:system-ui,sans-serif;margin:20px;background:#fafafa;color:#222}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:14px}
.card{background:#fff;border:2px solid #ddd;border-radius:8px;padding:10px;outline:none}
.card.active{border-color:#2563eb;box-shadow:0 0 0 3px #bfdbfe}.card.done{background:#f0fdf4}
.imgs{display:grid;grid-template-columns:repeat(3,1fr);gap:4px}.imgs img{width:100%;height:150px;object-fit:cover;border-radius:4px;background:#eee}
.meta{font-size:12px;margin:6px 0;color:#777} select{width:100%;padding:6px}
button{padding:10px 18px;font-size:15px;margin:10px 0}.legend{font-size:13px;line-height:1.6}</style></head><body>
<h1>Audit : quelle est la vraie classe ?</h1>
<p>__N__ bâtiments. Clique une carte puis tape un chiffre. « je_ne_sais_pas » si les photos ne permettent pas de trancher.
Le modèle ne te montre pas sa proposition, pour ne pas t'influencer.</p>
<div class="legend">__LEGEND__</div>
<button onclick="exportCsv()">Exporter audit_labels.csv</button> <span id="count"></span>
<div class="grid">__CARDS__</div>
<script>
const classes = __OPTIONS__;
const cards = [...document.querySelectorAll('.card')];
let active = null;
function setActive(c){ if(active) active.classList.remove('active'); active=c; if(c){c.classList.add('active'); c.scrollIntoView({block:'center'});} }
function upd(){ const s=cards.map(c=>c.querySelector('select'));
  s.forEach(x=>x.closest('.card').classList.toggle('done',x.value!==''));
  document.getElementById('count').textContent=s.filter(x=>x.value!=='').length+' / '+s.length+' renseignés'; }
function save(c){ try{ localStorage.setItem('dxb_'+c.dataset.id, c.querySelector('select').value);}catch(e){} }
cards.forEach(c=>{ try{ const v=localStorage.getItem('dxb_'+c.dataset.id); if(v) c.querySelector('select').value=v; }catch(e){}
  c.addEventListener('click',()=>setActive(c)); c.querySelector('select').addEventListener('change',()=>{save(c);upd();}); });
document.addEventListener('keydown',e=>{ if(!active||e.target.tagName==='SELECT') return;
  const k=e.key; let idx = (k>='1'&&k<='9') ? Number(k)-1 : (k==='0' ? classes.length-1 : -1);
  if(idx>=0 && idx<classes.length){ active.querySelector('select').value=classes[idx]; save(active); upd();
    const i=cards.indexOf(active); setActive(cards[Math.min(i+1,cards.length-1)]); }
  if(k==='ArrowRight'){ setActive(cards[Math.min(cards.indexOf(active)+1,cards.length-1)]); }
  if(k==='ArrowLeft'){ setActive(cards[Math.max(cards.indexOf(active)-1,0)]); } });
upd(); if(cards.length) setActive(cards.find(c=>c.querySelector('select').value==='')||cards[0]);
function exportCsv(){ const rows=[['building_id','ml_class','human_class','source']];
  cards.forEach(c=>rows.push([c.dataset.id,c.dataset.ml,c.querySelector('select').value,'__SOURCE__']));
  const csv=rows.map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
  a.download='audit_labels.csv';a.click(); }
</script></body></html>"""


def pick(cands, n, strategy):
    """cands : [(id, classe prédite, proba, hash)] -> liste d'au plus n éléments."""
    chosen = []
    if strategy in ("uncertain", "mixed"):
        k = n if strategy == "uncertain" else n // 2
        chosen = sorted(cands, key=lambda c: c[2])[:k]
    if strategy in ("random", "mixed"):
        taken = {c[0] for c in chosen}
        by_class = {}
        for c in sorted(cands, key=lambda c: c[3]):
            if c[0] not in taken:
                by_class.setdefault(c[1], []).append(c)
        queues, rnd = list(by_class.values()), []
        while len(chosen) + len(rnd) < n and any(queues):
            for q in queues:
                if q and len(chosen) + len(rnd) < n:
                    rnd.append(q.pop(0))
        chosen += rnd
    return chosen


def quoted(ids):
    return ",".join("'" + str(i).replace("'", "''") + "'" for i in ids) or "''"


def photos_of(con, source, ids):
    """(bâtiment, photo) pour les bâtiments choisis."""
    if source == "vision":
        return con.execute(f"SELECT building_id, photo_id FROM vision_photos WHERE building_id IN ({quoted(ids)})").fetchall()
    return con.execute(f"""SELECT pb.building_id, p.id FROM photo_building pb JOIN photos p ON p.id = pb.photo_id
                           WHERE pb.building_id IN ({quoted(ids)}) AND NOT coalesce(p.is_pano, false)
                           ORDER BY pb.dist_m""").fetchall()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--strategy", choices=["random", "uncertain", "mixed"], default=None,
                    help="défaut : mixed ; random si --pred (mesure de précision sans biais)")
    ap.add_argument("--pred", help="n'auditer que les bâtiments prédits dans cette classe (ex. villa_maison) : précision d'une classe")
    ap.add_argument("--source", choices=["vision", "ml"], default="vision")
    args = ap.parse_args()
    cfg = load_config()
    with step("09_audit_sample") as rec:
        con = connect(cfg)
        need = ["buildings", "vision_predictions", "vision_photos"] if args.source == "vision" else \
            ["buildings", "ml_predictions", "photo_building", "photos"]
        for t in need:
            if not table_exists(con, t):
                raise RuntimeError(f"Table {t} absente : lance le pipeline (étape {'11' if args.source == 'vision' else '08'})")
        if args.source == "vision":
            cands = con.execute("""SELECT v.building_id, v.pred_class, v.proba, hash(v.building_id)
                                   FROM vision_predictions v JOIN buildings b ON b.id = v.building_id
                                   WHERE b.class_method IS DISTINCT FROM 'human'""").fetchall()
        else:
            cands = con.execute("""SELECT p.building_id, p.pred_class, p.proba, hash(p.building_id)
                                   FROM ml_predictions p JOIN buildings b ON b.id = p.building_id
                                   WHERE b.class_method IS DISTINCT FROM 'human'""").fetchall()
        if args.pred:
            cands = [c for c in cands if c[1] == args.pred]
            if not cands:
                raise RuntimeError(f"Aucun bâtiment prédit « {args.pred} » parmi les candidats")
        strategy = args.strategy or ("random" if args.pred else "mixed")
        chosen = pick(cands, args.n, strategy)
        photos = {}
        for b, pid in photos_of(con, args.source, [c[0] for c in chosen]):
            f = path("data", "media", "mapillary", pid.split("/")[-1] + ".jpg")
            if os.path.exists(f) and len(photos.setdefault(b, [])) < 3:
                photos[b].append(pid.split("/")[-1])
        con.close()
        chosen = [c for c in chosen if photos.get(c[0])]
        if not chosen:
            raise RuntimeError("Aucune photo locale pour les bâtiments candidats : lance 11_vision_classify.py d'abord")
        options = '<option value="">- choisir -</option>' + "".join(f'<option value="{c}">{c}</option>' for c in CLASSES)
        cards = "".join(
            f'<div class="card" tabindex="0" data-id="{html.escape(b)}" data-ml="{html.escape(c)}"><div class="imgs">'
            + "".join(f'<img src="../data/media/mapillary/{p}.jpg" loading="lazy" alt="photo">' for p in photos[b])
            + f'</div><div class="meta">{html.escape(b)}</div><select>{options}</select></div>'
            for b, c, _p, _h in chosen)
        legend = " &nbsp; ".join(f"<b>{(i + 1) % 10}</b> {c}" for i, c in enumerate(CLASSES))
        out = path("reports", "audit_sample.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(PAGE.replace("__N__", str(len(chosen))).replace("__CARDS__", cards).replace("__LEGEND__", legend)
                    .replace("__OPTIONS__", str(CLASSES)).replace("__SOURCE__", args.source))
        rec["metrics"] = {"n": len(chosen), "strategy": strategy, "source": args.source, "pred": args.pred, "file": out}
        with open(path("reports", "audit_sample_meta.json"), "w", encoding="utf-8") as f:     # lu par audit_score si l'export n'a pas de colonne source
            json.dump({"source": args.source, "strategy": strategy, "pred": args.pred, "n": len(chosen), "ts": now()}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
