"""Provenance des étiquettes : humain d'un côté, annotateurs IA de l'autre.

Pourquoi : `labels/human_labels.csv` est appliqué par 03/12/13 comme classe « human » (confiance 1,0, priorité absolue) et sert de vérité
terrain à 11 (évaluation, sonde) et aux portes d'application (borne basse >= 0,70). Y mélanger des étiquettes d'une IA fait passer un
accord avec cette IA pour une exactitude. Deux annotateurs IA (Claude, ChatGPT) s'accordent à 55 % (kappa 0,46) sur 78 bâtiments communs :
aucun n'est une vérité terrain. Les étiquettes IA vont dans `labels/ai_labels.csv` (une ligne par bâtiment ET par annotateur) ;
`consensus` en tire des étiquettes « argent » (au moins N annotateurs d'accord), utiles pour apprendre et pour prioriser un arbitrage humain,
jamais pour déclarer qu'une porte est franchie.

    python src\\labels_tool.py demote  C:\\...\\audit_labels_100.csv --labeler ia_a   # retire du magasin humain, range chez les IA
    python src\\labels_tool.py import-ai C:\\...\\audit_100_complete.csv --labeler ia_b
    python src\\labels_tool.py status                                                # comptes, accord deux à deux, consensus
    python src\\labels_tool.py consensus --min 2                                     # écrit labels/consensus_labels.csv
    python src\\labels_tool.py rename ia_a ia_claude                                  # renomme un annotateur
"""
import argparse
import csv
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone

HUMAN_FIELDS = ["building_id", "human_class", "ml_class", "audited_at"]
AI_FIELDS = ["building_id", "labeler", "label", "ml_class", "confidence", "comment", "imported_at"]
UNSURE = "je_ne_sais_pas"


def sniff_delimiter(first_line):
    """`,` par défaut ; `;` ou tabulation si l'en-tête en contient davantage (CSV réenregistré par Excel en français : « ; »)."""
    counts = {d: first_line.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] > counts[","] else ","


def read_rows(p):
    """Lit un CSV UTF-8 (avec ou sans BOM), séparateur détecté. Liste vide si le fichier n'existe pas."""
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    if not text.strip():
        return []
    delim = sniff_delimiter(text.splitlines()[0])
    return list(csv.DictReader(text.splitlines(), delimiter=delim))


def rename_labeler(ai_rows, old, new):
    """Renomme un annotateur. Refuse si `new` a déjà des étiquettes sur les mêmes bâtiments (on ne fusionne pas en silence)."""
    have = {r["building_id"] for r in ai_rows if r["labeler"] == new}
    clash = [r["building_id"] for r in ai_rows if r["labeler"] == old and r["building_id"] in have]
    if clash:
        raise ValueError(f"{len(clash)} bâtiments déjà étiquetés par {new} : renommage refusé")
    out = [dict(r, labeler=new) if r["labeler"] == old else r for r in ai_rows]
    return out, sum(r["labeler"] == old for r in ai_rows)


def write_rows(p, fields, rows):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def import_ai(ai_rows, source_rows, labeler, ts=None):
    """Ajoute/remplace les étiquettes de `labeler` (clé : bâtiment + annotateur). Retourne (lignes mises à jour, nombre ajoutés, remplacés)."""
    ts = ts or _now()
    idx = {(r["building_id"], r["labeler"]): r for r in ai_rows}
    added = replaced = 0
    for r in source_rows:
        lab = (r.get("human_class") or r.get("label") or "").strip()
        if not r.get("building_id") or not lab:
            continue
        new = {"building_id": r["building_id"], "labeler": labeler, "label": lab, "ml_class": r.get("ml_class", ""),
               "confidence": r.get("confidence", ""), "comment": r.get("comment", ""), "imported_at": ts}
        key = (new["building_id"], labeler)
        added += key not in idx
        replaced += key in idx and idx[key]["label"] != lab
        idx[key] = new
    return sorted(idx.values(), key=lambda r: (r["building_id"], r["labeler"])), added, replaced


def demote(human_rows, ai_rows, source_rows, labeler, ts=None):
    """Retire du magasin humain les lignes de `source_rows` (même bâtiment ET même classe : un vrai label humain différent est conservé)
    et les range chez les annotateurs IA. Retourne (human_rows, ai_rows, nombre déplacé)."""
    want = {r["building_id"]: (r.get("human_class") or "").strip() for r in source_rows if (r.get("human_class") or "").strip()}
    keep, moved = [], []
    for r in human_rows:
        if r["building_id"] in want and want[r["building_id"]] == (r.get("human_class") or "").strip():
            moved.append({"building_id": r["building_id"], "human_class": r["human_class"], "ml_class": r.get("ml_class", "")})
        else:
            keep.append(r)
    ai_rows, _, _ = import_ai(ai_rows, moved, labeler, ts)
    return keep, ai_rows, len(moved)


def consensus(ai_rows, min_agree=2):
    """{bâtiment: (classe, annotateurs)} : au moins `min_agree` annotateurs donnent la même classe (hors « je_ne_sais_pas »)
    et aucune autre classe n'a autant de voix."""
    by = defaultdict(dict)
    for r in ai_rows:
        if r["label"] and r["label"] != UNSURE:
            by[r["building_id"]][r["labeler"]] = r["label"]
    out = {}
    for b, votes in by.items():
        top = Counter(votes.values()).most_common(2)
        if top[0][1] >= min_agree and (len(top) == 1 or top[1][1] < top[0][1]):
            out[b] = (top[0][0], sorted(a for a, c in votes.items() if c == top[0][0]))
    return out


def pairwise(ai_rows):
    """{(a, b): (n communs, accord, kappa de Cohen)} entre annotateurs, hors « je_ne_sais_pas »."""
    by = defaultdict(dict)
    for r in ai_rows:
        if r["label"] and r["label"] != UNSURE:
            by[r["labeler"]][r["building_id"]] = r["label"]
    res = {}
    names = sorted(by)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            common = sorted(set(by[a]) & set(by[b]))
            if not common:
                continue
            n = len(common)
            po = sum(by[a][k] == by[b][k] for k in common) / n
            ca, cb = Counter(by[a][k] for k in common), Counter(by[b][k] for k in common)
            pe = sum(ca[c] * cb[c] for c in ca) / (n * n)
            res[(a, b)] = (n, po, (po - pe) / (1 - pe) if pe < 1 else 1.0)
    return res


def status_text(human_rows, ai_rows, min_agree=2):
    lines = [f"Étiquettes humaines (labels/human_labels.csv) : {len([r for r in human_rows if r.get('human_class')])}"]
    per = Counter(r["labeler"] for r in ai_rows)
    unsure = Counter(r["labeler"] for r in ai_rows if r["label"] == UNSURE)
    for a in sorted(per):
        lines.append(f"Annotateur IA {a} : {per[a]} lignes dont {unsure[a]} « {UNSURE} »")
    for (a, b), (n, po, k) in sorted(pairwise(ai_rows).items()):
        lines.append(f"Accord {a} / {b} : {po:.0%} sur {n} bâtiments communs (kappa {k:.2f})")
    cons = consensus(ai_rows, min_agree)
    lines.append(f"Consensus >= {min_agree} annotateurs : {len(cons)} bâtiments " + str(dict(Counter(c for c, _ in cons.values()))))
    ml = {}
    for r in ai_rows:
        if r.get("ml_class"):
            ml[r["building_id"]] = r["ml_class"]
    if cons:
        ok = sum(ml.get(b) == c for b, (c, _) in cons.items() if b in ml)
        n = sum(1 for b in cons if b in ml)
        if n:
            lines.append(f"Exactitude de la prédiction auditée contre le consensus : {ok}/{n} = {ok / n:.0%} (n petit, étiquettes IA : indicatif)")
    return "\n".join(lines)


def main():
    from common import path                                            # import tardif : les fonctions ci-dessus restent testables sans dépendances
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("demote", "import-ai"):
        p = sub.add_parser(name)
        p.add_argument("csv")
        p.add_argument("--labeler", required=True, help="nom de l'annotateur (ex. ia_claude, ia_chatgpt, ia_a)")
    rn = sub.add_parser("rename")
    rn.add_argument("old")
    rn.add_argument("new")
    sub.add_parser("status").add_argument("--min", type=int, default=2)
    sub.add_parser("consensus").add_argument("--min", type=int, default=2)
    args = ap.parse_args()
    hp, ap_, cp = path("labels", "human_labels.csv"), path("labels", "ai_labels.csv"), path("labels", "consensus_labels.csv")
    human, ai = read_rows(hp), read_rows(ap_)
    if args.cmd in ("demote", "import-ai"):
        src = read_rows(args.csv)
        usable = [r for r in src if r.get("building_id") and (r.get("human_class") or r.get("label") or "").strip()]
        print(f"{args.csv} : {len(src)} lignes lues, {len(usable)} avec building_id et classe ; colonnes : {list(src[0].keys()) if src else []}")
        if not usable:
            raise SystemExit("Aucune ligne exploitable (il faut les colonnes building_id et human_class) : rien n'a été importé.")
        if args.cmd == "demote":
            human, ai, n = demote(human, ai, src, args.labeler)
            write_rows(hp, HUMAN_FIELDS, human)
            write_rows(ap_, AI_FIELDS, ai)
            print(f"{n} étiquettes retirées du magasin humain et rangées chez {args.labeler}")
        else:
            ai, added, replaced = import_ai(ai, src, args.labeler)
            write_rows(ap_, AI_FIELDS, ai)
            print(f"{added} ajoutées, {replaced} modifiées chez {args.labeler}")
        print(status_text(human, ai))
    elif args.cmd == "rename":
        ai, n = rename_labeler(ai, args.old, args.new)
        write_rows(ap_, AI_FIELDS, ai)
        print(f"{n} lignes renommées {args.old} -> {args.new}")
        print(status_text(human, ai))
    elif args.cmd == "status":
        print(status_text(human, ai, args.min))
    else:
        cons = consensus(ai, args.min)
        write_rows(cp, ["building_id", "class", "annotators"], [{"building_id": b, "class": c, "annotators": "|".join(a)} for b, (c, a) in sorted(cons.items())])
        print(f"{len(cons)} étiquettes de consensus écrites dans {cp}")


if __name__ == "__main__":
    main()
