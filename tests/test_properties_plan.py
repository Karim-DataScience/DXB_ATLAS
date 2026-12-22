import properties_plan as pp

SAMPLE = """Bien\tVille\tSource\tPrix\tStatut\tDernier scrape
The Bridge#12\tDubai Sports City\tStake\tAED 888,889\tExit window\t15 déc. 2026
The Bridge#10\tDubai Sports City\tStake\tAED 526,906\tExit window\t15 déc. 2026
The Bridge#5\tDubai Sports City\tStake\tAED 384,375\tExit window\t15 déc. 2026
Marina Tower#117\tDubai Marina\tStake\tAED 3,200,000\tExit window\t15 déc. 2026
The Sterling East House#713\tBusiness Bay\tStake\tAED 2,171,000\tFinancé\t15 déc. 2026
Standpoint A#42\tDowntown Dubai\tStake\tAED 2,150,000\tSorti\t15 déc. 2026
Dubai Gate 2#36\tJumeirah Lakes Towers\tStake\tAED 765,363\tSorti\t15 déc. 2026
The Bay#747\tBusiness Bay\tStake\tAED 1,173,000\tListing\t15 déc. 2026
The Residences II 1#123\tDowntown Dubai\tStake\tAED 4,482,391\tExit window\t08 déc. 2026
Time Place#1\tDubai Marina\tStake\tAED 660,000\tSorti\t23 nov. 2026
Burj Daman#201\tDIFC\tStake\tAED 2,433,000\tSorti\t23 nov. 2026
City Walk 18A#737\tCity Walk\tStake\tAED 2,881,000\tFinancé\t08 déc. 2026
"""


def test_split_property_and_parse_table_handle_header_blank_lines_and_delimiters():
    assert pp.split_property("The Bridge#12") == ("The Bridge", "12") and pp.split_property("Seul") == ("Seul", "")
    rows = pp.parse_table(SAMPLE + "\n")
    assert len(rows) == 12 and rows[0]["bien"] == "The Bridge#12" and rows[3]["statut"] == "Exit window"
    semi = pp.parse_table("A#1;Dubai Marina;Stake;AED 1;Listing\nBien;Ville;Source;Prix;Statut")
    spaced = pp.parse_table("A#1   Dubai Marina   Stake   AED 1,000   Listing")
    assert len(semi) == 1 and semi[0]["ville"] == "Dubai Marina" and len(spaced) == 1 and spaced[0]["prix"] == "AED 1,000"
    assert pp.parse_table("trop court\tseulement") == []


def test_plan_groups_by_zone_counts_active_and_lists_unknown_communities():
    p = pp.plan(pp.parse_table(SAMPLE))
    z = p["zones"]
    assert z["pilot_marina"]["biens"] == 3 and z["pilot_marina"]["actifs"] == 1                 # Marina Tower actif ; Time Place et Dubai Gate 2 sortis
    assert z["downtown_bay"]["biens"] == 6 and z["downtown_bay"]["actifs"] == 4                  # Sterling, The Bay, Residences II, City Walk actifs
    assert z["autres"]["biens"] == 3 and p["inconnus"] == {"Dubai Sports City": 3}
    assert ("The Bridge", "Dubai Sports City", 3, 3) in p["immeubles"] and p["immeubles"][0][2] == 3          # un même immeuble regroupe 3 biens
    assert p["statuts"]["Sorti"] == 4 and sum(p["statuts"].values()) == 12
    assert {r["zone"] for r in p["lignes"]} == {"pilot_marina", "downtown_bay", "autres"}
    assert [r for r in p["lignes"] if r["bien"] == "Dubai Gate 2"][0]["remarque"].startswith("bord")


def test_zone_of_is_case_insensitive_and_unknown_is_none():
    assert pp.zone_of("  BUSINESS BAY ")[0] == "downtown_bay" and pp.zone_of("Meydan") == (None, "") and pp.zone_of(None) == (None, "")
