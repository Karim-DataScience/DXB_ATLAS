import models_scan as ms


def test_clean_name_strips_place_suffix_the_accents_and_punctuation():
    assert ms.clean_name("Marina 101 - Dubai marina") == "marina 101"
    assert ms.clean_name("The Princess Tower - Dubai Marina.glb") == "princess tower"
    assert ms.clean_name("Burj_Crown_emaar_-_Dubai-8e475186") != ms.clean_name("Burj Crown")      # un identifiant Sketchfab en fin de nom ne se nettoie pas : correspondance douteuse
    assert ms.clean_name("Café  Tower (Dubai)") == "cafe tower"


def test_propose_adds_sure_matches_flags_doubtful_and_skips_known_buildings():
    names = ["Marina 101", "Princess Tower", "Ciel Tower", "Cayan Tower", "Torch", "Burj Residences 4"]
    listing = {"princess_tower": ["model.glb"], "Marina 101 - Dubai marina": ["Marina 101.glb"], "ciel": ["Ciel Tower - Dubai marina.glb"], "cayan_towr": ["model.glb"],
               "burj_crown": ["model.glb"], "burj_residences_3": ["model.glb"], "vide": []}
    new, report = ms.propose(listing, names, existing_buildings=["Princess Tower"])
    assert sorted(e["building"] for e in new) == ["Cayan Tower", "Ciel Tower", "Marina 101"]       # « cayan_towr » : faute de frappe tolérée
    assert {e["file"] for e in new} == {"ciel/Ciel Tower - Dubai marina.glb", "Marina 101 - Dubai marina/Marina 101.glb", "cayan_towr/model.glb"}
    text = "\n".join(report)
    assert "princess_tower -> « Princess Tower » : déjà au manifeste" in text and "burj_residences_3 -> « Burj Residences 4 » ? (0.80) douteux" in text and "douteux" in text
    assert "burj_crown : aucun bâtiment" in text and "vide : aucun .glb" in text


def test_best_match_prefers_file_name_over_a_meaningless_folder_name():
    new, _ = ms.propose({"dl_2026_12_13": ["The Princess Tower - Dubai Marina.glb"]}, ["Princess Tower"])
    assert new[0]["building"] == "Princess Tower" and new[0]["file"] == "dl_2026_12_13/The Princess Tower - Dubai Marina.glb"
