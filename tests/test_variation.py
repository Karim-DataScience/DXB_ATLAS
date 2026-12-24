import numpy as np
import test_facades as tf

import islands

tf.SPEC.update({"ShaderNodeAttribute": ((), ("Color", "Vector", "Fac", "Alpha")),
                "ShaderNodeCombineXYZ": (("X", "Y", "Z"), ("Vector",)),
                "ShaderNodeTexWhiteNoise": (("Vector", "W"), ("Value", "Color"))})


def test_one_value_per_building_even_with_split_vertices():
    tri = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    # deux faces d'un même bâtiment (sommets dupliqués), une face d'un autre
    pos = np.vstack([tri, tri[[1, 2]], [[1, 1, 0]], tri + 50])
    v = islands.island_values(pos, np.arange(9), [3, 3, 3])
    assert len(set(v[:6])) == 1 and len(set(v[6:])) == 1 and v[0] != v[6]
    assert ((v >= 0) & (v < 1)).all()


def test_long_strip_is_a_single_island():
    pos = np.array([[i // 2, i % 2, 0] for i in range(402)], float)
    faces = np.array([[i, i + 1, i + 3, i + 2] for i in range(0, 400, 2)]).ravel()
    assert len(set(islands.island_values(pos, faces, [4] * 200))) == 1


def test_variation_builds_on_every_building_style():
    mats = [tf.make_material(n)[0] for n in ("tour", "inconnu", "villa_maison", "contexte")]
    mod = tf.load_facades(mats)
    ok, ko = mod.apply(gloss=True, vary=True)
    assert len(ok) == 4 and not ko
    for m in mats:
        assert any(n.kind == "ShaderNodeAttribute" for n in m.node_tree.items)
