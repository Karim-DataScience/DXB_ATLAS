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
    assert ct.save(root, "a", Image.new("RGB", (64, 64)), "comfyui/1") is False


def _facade(period=40, size=400, bay=50):
    y, x = np.mgrid[0:size, 0:size]
    a = np.where(((y % period) < period * 0.6) & ((x % bay) < bay * 0.7), 40, 220).astype(np.uint8)
    return Image.fromarray(np.dstack([a, a, a]))


def test_floors_are_measured_and_tile_wraps_without_mirror(tmp_path):
    assert abs(ct.floor_period(_facade()) - 40) <= 1
    out = np.asarray(ct.tileable(_facade()), int)
    assert out.shape[0] % 40 == 0 and out.shape[1] % 50 == 0                      # nombre entier d'étages et de travées
    assert ct.save(str(tmp_path), "a", _facade(), "comfyui/1") is True
    v = pt.load_index(str(tmp_path))["a"]
    assert abs(v["height_m"] - out.shape[0] / 40 * 3.5) < 0.6 and abs(v["width_m"] / v["height_m"] - out.shape[1] / out.shape[0]) < 0.02


def test_zimage_is_detected_and_custom_workflow_filled():
    names = {"UNETLoader": ["wan2.2.safetensors", "z_image_turbo_bf16.safetensors"], "CLIPLoader": ["qwen_3_4b.safetensors"],
             "VAELoader": ["flux2-vae.safetensors", "ae.safetensors"]}
    comfy = types.SimpleNamespace(choices=lambda kind, field: names[kind])
    z = ct.find_zimage(comfy)
    assert z == ("z_image_turbo_bf16.safetensors", "qwen_3_4b.safetensors", "ae.safetensors")
    assert ct.zimage_workflow(*z, "p", 1, 1024)["8"]["inputs"]["steps"] == 8
    names["VAELoader"] = []
    assert ct.find_zimage(comfy) is None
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
