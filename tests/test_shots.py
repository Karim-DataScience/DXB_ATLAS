import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_every_shot_has_what_render_ps1_needs():
    with open(os.path.join(ROOT, "shots.json"), encoding="utf-8") as f:
        shots = json.load(f)
    with open(os.path.join(ROOT, "blender", "drone_scene.py"), encoding="utf-8") as f:
        script = f.read()
    assert shots
    for shot in shots.values():
        assert {"area", "tower", "hdri", "check_frames", "args"} <= set(shot)
        for arg in (a for a in shot["args"] if a.startswith("--")):
            assert f'"{arg}"' in script, arg
