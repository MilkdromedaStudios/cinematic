"""How surfaces catch the light: clear glass, polished floors with wear in the shine, rain-wet ground with puddles, strand detail by size in frame."""
import math
import bpy
import kit
from kit import R

WET = ("concrete_pavement", "asphalt", "grey_roof_tiles", "forest_ground", "red_brick", "stone", "kerb", "galv", "concrete_floor", "road", "walk", "path")
def _noise(t, scale, detail=3, vec=None):
    n = t.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; c = t.nodes.new("ShaderNodeTexCoord"); t.links.new(c.outputs["Object"], n.inputs["Vector"]); return n.outputs[0]
def _map(t, s, a, b, c, d):
    m = t.nodes.new("ShaderNodeMapRange"); m.interpolation_type = "SMOOTHSTEP"; t.links.new(s, m.inputs[0])
    for i, v in enumerate((a, b, c, d), 1): m.inputs[i].default_value = v
    return m.outputs[0]
def _bsdf(m):
    try: return kit.bsdf(m) if m.use_nodes else None
    except (KeyError, StopIteration, IndexError): return None

def polish(m):
    """a varnished floor is never evenly shiny: footfall and wiping leave soft patches in the reflection"""
    b = _bsdf(m)
    if not b or m.get("polished") or b.inputs["Coat Weight"].default_value < .1 or not any(n.type == "TEX_IMAGE" and n.projection == "BOX" for n in m.node_tree.nodes): return
    t = m.node_tree; m["polished"] = 1; I = b.inputs; w = I["Coat Weight"].default_value; I["Coat IOR"].default_value = 1.52
    t.links.new(_map(t, _noise(t, 1.7, 2), .34, .68, .035, .20), I["Coat Roughness"]); t.links.new(_map(t, _noise(t, .8, 0), .3, .7, min(1, w*1.5), w*.8), I["Coat Weight"])

def soak(m, amt):
    """rain: colours go deep, pores fill, water stands in the hollows"""
    b = _bsdf(m)
    if not b or m.get("soaked"): return
    t = m.node_tree; m["soaked"] = 1; I = b.inputs; L = t.links.new; pool = _map(t, _noise(t, .55, 4), .62-.22*amt, .70-.18*amt, 0, 1); c = I["Base Color"]
    x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "SCALE"; x.inputs[3].default_value = 1-.48*min(1, amt)
    if c.is_linked: L(c.links[0].from_socket, x.inputs[0])
    else: x.inputs[0].default_value = c.default_value[:3]
    L(x.outputs[0], c); g = t.nodes.new("ShaderNodeMath"); g.operation = "MULTIPLY_ADD"; g.inputs[1].default_value = -.42*amt; r = I["Roughness"]
    base = r.links[0].from_socket if r.is_linked else None; g.inputs[2].default_value = r.default_value; g.inputs[0].default_value = 1
    if base: L(base, g.inputs[2])
    L(g.outputs[0], r); L(_map(t, pool, 0, 1, .55*amt, 1), I["Coat Weight"]); L(_map(t, pool, 0, 1, .22, .012), I["Coat Roughness"]); I["Coat IOR"].default_value = 1.33

def apply(sc, J, S):
    kw = J["set"].get("kw", {}); rain = any(q["kind"] == "rain" for q in J.get("fx", [])); w = kw.get("wet"); wet = {"yes": .9, "no": 0, None: .9 if rain else 0}.get(w) if w in ("yes", "no", None) else float(w)
    for m in bpy.data.materials:
        if wet and m.name.startswith(WET): soak(m, min(1, wet))
        else: polish(m)

def lod(rig, px):
    """light scatters a few millimetres under the skin: only worth its rays when that is wider than about a pixel"""
    if px < 75:
        for o in rig.children:
            for m in o.data.materials:
                b = m and m.name.startswith(("skin", "eye")) and _bsdf(m)
                if b: b.inputs["Subsurface Weight"].default_value = 0
def thin(rig, px):
    """fewer, thicker strands for heads that are small in the picture. px: height of the head in pixels"""
    for o in list(rig.children):
        if o.get("role") != "strands": continue
        c = o.data; n = len(c.curves); keep = max(.10, min(1, (px/260)**1.15))
        if px < 9: o.hide_render = True; continue
        if keep > .93: continue
        q = 1/keep; drop = [i for i in range(n) if int(i/q) == int((i-1)/q) and i]; c.remove_curves(indices=drop); a = c.attributes["radius"]; import numpy as np; v = np.empty(len(c.points), "f4"); a.data.foreach_get("value", v); a.data.foreach_set("value", v*min(2.6, keep**-.42))
