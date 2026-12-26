import importlib.util
import os

_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender", "ground_variation.py")
_spec = importlib.util.spec_from_file_location("ground_variation", _path)
ground_variation = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ground_variation)


class Socket:
    def __init__(self):
        self.default_value, self.is_linked, self.links = (0.5, 0.5, 0.5, 1.0), False, []


class Node:
    def __init__(self):
        self.inputs, self.outputs = Sockets(), Sockets()


class Sockets(dict):
    def __missing__(self, key):
        self[key] = Socket()
        return self[key]


class Tree:
    def __init__(self):
        self.made, self.wired = [], []
        self.nodes = type("N", (), {"new": lambda _s, kind: self.made.append(kind) or Node()})()
        self.links = type("L", (), {"new": lambda _s, a, b: self.wired.append((a, b))})()


def test_variation_multiplies_the_existing_colour():
    nt, bsdf = Tree(), Node()
    ground_variation.build(nt, bsdf)
    assert "ShaderNodeTexNoise" in nt.made and "ShaderNodeMix" in nt.made
    assert nt.wired[-1][1] is bsdf.inputs["Base Color"]
