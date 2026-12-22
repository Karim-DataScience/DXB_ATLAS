r"""Plan de production à partir de la liste des biens (export du scraping Stake) : quelles zones et quels immeubles couvrent le plus de biens ACTIFS.

  python src\properties_plan.py labels\properties.tsv          # colonnes : Bien, Ville, Source, Prix, Statut, Dernier scrape (copier-coller du tableau, séparé par tabulations)

Sortie : résumé à l'écran + reports\properties_plan.csv (bien, unité, ville, zone, statut, actif). Un bien est « actif » tant que son statut n'est pas « Sorti ».
`ZONES` associe une ville/quartier à une zone du projet (`config.yaml: areas`) ; les quartiers inconnus sont listés pour être géolocalisés. Pur : testé hors base.
"""
import csv
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# quartier (minuscules) -> (zone du projet, remarque). `pilot_marina` couvre aussi JBR ; JLT est au bord de l'emprise (couverture partielle).
ZONES = {
    "dubai marina": ("pilot_marina", ""), "jumeirah beach residence": ("pilot_marina", ""), "jbr": ("pilot_marina", ""),
    "jumeirah lakes towers": ("pilot_marina", "bord de l'emprise : couverture partielle"),
    "downtown dubai": ("downtown_bay", ""), "business bay": ("downtown_bay", ""), "difc": ("downtown_bay", ""), "city walk": ("downtown_bay", ""),
}
INACTIVE = {"sorti"}


def split_property(bien):
    """« The Bridge#12 » -> (« The Bridge », « 12 ») ; sans # : (nom, «»)."""
    name, _, unit = (bien or "").partition("#")
    return name.strip(), unit.strip()


def parse_table(text):
    """Lignes du tableau -> [{bien, ville, source, prix, statut, scrape}]. Séparateur : tabulation, sinon « ; », sinon 2 espaces ou plus. L'en-tête (1re colonne « Bien ») est ignorée."""
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if "\t" in line:
            cells = [c.strip() for c in line.split("\t")]
        elif ";" in line:
            cells = [c.strip() for c in line.split(";")]
        else:
            cells = [c.strip() for c in re.split(r"\s{2,}", line.strip())]
        if not cells or cells[0].lower() == "bien" or len(cells) < 5:
            continue
        rows.append({"bien": cells[0], "ville": cells[1], "source": cells[2], "prix": cells[3], "statut": cells[4], "scrape": cells[5] if len(cells) > 5 else ""})
    return rows


def zone_of(ville):
    return ZONES.get((ville or "").strip().lower(), (None, ""))


def plan(rows):
    """Résumé : par zone (biens, actifs, immeubles distincts), immeubles les plus fréquents, statuts, quartiers non rattachés."""
    zones = defaultdict(lambda: {"biens": 0, "actifs": 0, "immeubles": set(), "villes": Counter()})
    statuts, immeubles, inconnus = Counter(), defaultdict(lambda: {"unites": 0, "actifs": 0, "ville": ""}), Counter()
    out = []
    for r in rows:
        name, unit = split_property(r["bien"])
        zone, note = zone_of(r["ville"])
        actif = r["statut"].strip().lower() not in INACTIVE
        key = zone or "autres"
        z = zones[key]
        z["biens"] += 1
        z["actifs"] += int(actif)
        z["immeubles"].add(name)
        z["villes"][r["ville"]] += 1
        statuts[r["statut"]] += 1
        b = immeubles[(name, r["ville"])]
        b["unites"] += 1
        b["actifs"] += int(actif)
        b["ville"] = r["ville"]
        if zone is None:
            inconnus[r["ville"]] += 1
        out.append({"bien": name, "unite": unit, "ville": r["ville"], "zone": key, "statut": r["statut"], "actif": int(actif), "remarque": note})
    return {"zones": {k: {"biens": v["biens"], "actifs": v["actifs"], "immeubles": len(v["immeubles"]), "villes": dict(v["villes"])} for k, v in zones.items()},
            "immeubles": sorted(((n, c["ville"], c["unites"], c["actifs"]) for (n, _v), c in immeubles.items()), key=lambda t: (-t[2], t[0])),
            "statuts": dict(statuts), "inconnus": dict(inconnus), "lignes": out}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8-sig") as f:
        rows = parse_table(f.read())
    if not rows:
        sys.exit("Aucune ligne lue : colonnes attendues Bien, Ville, Source, Prix, Statut (séparées par des tabulations).")
    p = plan(rows)
    total = len(rows)
    print(f"{total} biens lus ; statuts : {p['statuts']}")
    print("\nZones (biens / actifs / immeubles distincts) :")
    for k, v in sorted(p["zones"].items(), key=lambda kv: -kv[1]["actifs"]):
        print(f"  {k:14s} {v['biens']:4d} ({100 * v['biens'] / total:4.1f} %)  actifs {v['actifs']:4d}  immeubles {v['immeubles']:3d}")
    print("\nImmeubles avec plusieurs biens :")
    for n, ville, u, a in [t for t in p["immeubles"] if t[2] > 1][:15]:
        print(f"  {n} ({ville}) : {u} biens, {a} actifs")
    if p["inconnus"]:
        print("\nQuartiers à géolocaliser (non rattachés à une zone) :")
        for v, c in sorted(p["inconnus"].items(), key=lambda kv: -kv[1])[:30]:
            print(f"  {v} : {c}")
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports", "properties_plan.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["bien", "unite", "ville", "zone", "statut", "actif", "remarque"])
        w.writeheader()
        w.writerows(p["lignes"])
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
