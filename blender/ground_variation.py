"""Grandes taches claires et sombres sur le sol, pour casser l'aplat vu d'en haut (la texture de 6 m se répète à l'identique)."""
LAYERS = {"ground", "urban", "plaza", "grass", "path"}
PATCH_M = 140.0
LOW, HIGH = 0.78, 1.12      # multiplicateur de la couleur


def _node(nt, kind, values=()):
    n = nt.nodes.new(kind)
    for i, v in values:
        n.inputs[i].default_value = v
    return n


def build(nt, bsdf):
    base = bsdf.inputs["Base Color"]
    mix = _node(nt, "ShaderNodeMix", ((0, 1.0),))
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    if base.is_linked:
        nt.links.new(base.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = tuple(base.default_value)
    geo = _node(nt, "ShaderNodeNewGeometry")
    noise = _node(nt, "ShaderNodeTexNoise", (("Scale", 1.0 / PATCH_M), ("Detail", 4.0)))
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    scale = _node(nt, "ShaderNodeMapRange", ((1, 0.35), (2, 0.65), (3, LOW), (4, HIGH)))
    nt.links.new(noise.outputs["Fac"], scale.inputs[0])
    nt.links.new(scale.outputs[0], mix.inputs[7])
    nt.links.new(mix.outputs[2], base)


def apply():
    """Retourne le nombre de matériaux de sol modifiés."""
    import bpy
    done = 0
    for mat in bpy.data.materials:
        if mat.name.split(".")[0] in LAYERS and mat.use_nodes:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                build(mat.node_tree, bsdf)
                done += 1
    return done
