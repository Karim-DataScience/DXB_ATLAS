import importlib.util
import os
import sys
import types

sys.modules.setdefault("bpy", types.ModuleType("bpy"))
_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender", "surfaces.py")
_spec = importlib.util.spec_from_file_location("surfaces_mean", _path)
surfaces = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(surfaces)


def test_mean_colour_is_linear():
    white_and_black = [1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    assert surfaces.linear_mean(white_and_black) == (0.5, 0.5, 0.5)
    assert abs(surfaces.linear_mean([0.5, 0.5, 0.5, 1.0])[0] - 0.214) < 0.001
