import io
import json
import types

import numpy as np
import requests
from PIL import Image

import comfy_textures as ct
import photo_textures as pt


def _root(tmp_path):
    (tmp_path / "labels").mkdir()
    (tmp_path / "labels" / "fiches_tours.csv").write_text(
        "id;nom;distance_m;style;couleur_facade;couleur_vitrage\na;Tour A;10;pierre;sable;bronze\nb;Tour B;20;;;\nc;Tour C;30;balcons;blanc;bleu\n",
        encoding="utf-8-sig")
    return str(tmp_path)


def test_gen_end_to_end_with_fake_server(tmp_path, monkeypatch):
    root, sent = _root(tmp_path), []
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 100, 50)).save(buf, "PNG")

    def get(url, **kw):
        if "object_info" in url:
            data = {"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["m_xl.safetensors"]]}}}}
        elif "history" in url:
            data = {"p1": {"outputs": {"7": {"images": [{"filename": "x.png", "subfolder": "", "type": "output"}]}}}}
        else:
            data = {}
        return types.SimpleNamespace(json=lambda: data, content=buf.getvalue(), raise_for_status=lambda: None)

    def post(url, json=None, **kw):
        sent.append(json["prompt"])
        return types.SimpleNamespace(status_code=200, json=lambda: {"prompt_id": "p1"})
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    ct.main(["gen", "--model", "m_xl.safetensors", "--max", "5"], root=root)
    assert set(pt.load_index(root)) == {"a", "c"} and len(sent) == 2                 # b n'a pas de style
    assert "limestone" in sent[0]["2"]["inputs"]["text"] and sent[0]["4"]["inputs"]["width"] == 1024
    ct.main(["gen", "--model", "m_xl.safetensors"], root=root)
    assert len(sent) == 2                                                             # déjà fait


def test_photo_facade_is_never_replaced(tmp_path):
    root = _root(tmp_path)
    folder = tmp_path / pt.FOLDER
    folder.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(folder / "a.jpg")
    (folder / "index.json").write_text(json.dumps({"a": {"width_m": 1, "height_m": 1, "photo_id": "mly/1"}}))
    assert ct.save(root, "a", Image.new("RGB", (64, 64)), 28, 8, "comfyui/1") is False


def test_tileable_edges_match_and_custom_workflow_is_filled():
    noise = Image.fromarray((np.random.default_rng(0).random((100, 100, 3)) * 255).astype(np.uint8))
    out = np.asarray(ct.tileable(noise), int)
    assert np.array_equal(out[:, 0], out[:, -1]) and out.shape == (90, 100, 3)
    g = ct.fill({"1": {"inputs": {"text": "%PROMPT%", "noise_seed": 0}}}, 'a "b"', 5)
    assert g["1"]["inputs"] == {"text": 'a "b"', "noise_seed": 5}


def test_only_image_models_are_used():
    import pytest
    mine = ["ace_step_v1_3.5b.safetensors", "hunyuan_3d_v2.1.safetensors", "sam3.1_multiplex_fp16.safetensors"]
    with pytest.raises(SystemExit, match="Aucun modèle d'image"):
        ct.pick_model(mine)
    with pytest.raises(SystemExit, match="ne génère pas"):
        ct.pick_model(mine, mine[1])
    assert ct.pick_model(mine + ["v1-5.safetensors", "sd_xl_base_1.0.safetensors"]) == "sd_xl_base_1.0.safetensors"
