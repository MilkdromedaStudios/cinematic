"""Shared Blender helpers: isolated boot, materials, meshes, Poly Haven loading, texture downscaling."""
import colorsys, math, os, random, sys
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from cine.config import ASSETS, CACHE
R = math.radians
TEX = 1024          # texture size limit, set by the worker
DETAIL = 1.0        # scatter density / LOD choice

NAMED = dict(black="#0b0b0d", white="#e6e4de", grey="#6b6c70", gray="#6b6c70", red="#9c1c1c", crimson="#7a1020", orange="#c65a17", yellow="#d6a51e", mustard="#b5851b", gold="#b08a2e",
             green="#2e6b38", forest="#1f4229", olive="#59602f", mint="#8cc7a8", teal="#1b6d73", cyan="#2f9fb5", blue="#24509e", navy="#16233f", sky="#7fb0d8", purple="#573080", lavender="#a393c7",
             lilac="#b79fd0", violet="#6a3fa0", magenta="#a82a78", turquoise="#3aa79d", coral="#d8684f", peach="#e0a584", lime="#8fb03a", khaki="#a39264", indigo="#2f2f7a", pink="#d47f9e", brown="#5b3a22", tan="#b08d63", cream="#e4d8bb", beige="#c9b796", maroon="#561a22", denim="#34507a", charcoal="#26282c", brass="#b58a3a", copper="#a8603a", silver="#b9bcc2",
             blonde="#b48a4c", auburn="#5a2413", ginger="#8a3a14", darkbrown="#1f1209", lightbrown="#6a4526")

def rgb(c):
    """'#rrggbb' or colour name -> linear rgb tuple"""
    if not isinstance(c, str): return tuple(c)
    c = NAMED.get(c.lower(), c).lstrip("#")
    try: v = [int(c[i:i+2], 16)/255 for i in (0, 2, 4)]
    except ValueError: raise ValueError(f"unknown colour '{c}'")
    return tuple(x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in v)

def nodes(m):
    if not m.node_tree: m.use_nodes = True
    return m.node_tree
def bsdf(m): return next(n for n in nodes(m).nodes if n.type == "BSDF_PRINCIPLED")

def small(path, limit=None):
    """return a copy of the image no larger than the texture limit (cached on disk: saves RAM/VRAM and load time)"""
    limit = limit or TEX; from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as im:
        if max(im.size) <= limit: return path
        st = os.stat(path); import hashlib
        h = hashlib.sha1(f"{path}|{st.st_size}|{limit}".encode()).hexdigest()[:12]; ext = ".jpg" if im.mode == "RGB" else ".png"
        out = CACHE/"tex"/f"{os.path.splitext(os.path.basename(path))[0]}_{h}{ext}"
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True); k = limit/max(im.size); tmp = out.with_name(f"{os.getpid()}_{out.name}")
            im.resize((max(1, int(im.width*k)), max(1, int(im.height*k))), Image.LANCZOS).save(tmp, quality=93); os.replace(tmp, out)
        return os.fspath(out)

def image(path, data=False, limit=None):
    i = bpy.data.images.load(small(os.fspath(path), limit), check_existing=True)
    if data: i.colorspace_settings.name = "Non-Color"
    return i

_mats = {}
def mat(name, col=(.8, .8, .8), rough=.5, metal=0, coat=0, bump=0, bscale=60, emit=0, alpha=1, trans=0, noise=0, sheen=0):
    """procedural principled material; identical requests are shared"""
    k = (name, str(col), rough, metal, coat, bump, bscale, emit, alpha, trans, noise, sheen)
    if k in _mats:
        try: _mats[k].name; return _mats[k]
        except ReferenceError: pass
    m = bpy.data.materials.new(name); t = nodes(m); b = bsdf(m); c = (*rgb(col), 1); I = b.inputs; L = t.links.new
    I["Base Color"].default_value = c; I["Roughness"].default_value = rough; I["Metallic"].default_value = metal; I["Coat Weight"].default_value = coat
    I["Alpha"].default_value = alpha; I["Transmission Weight"].default_value = trans
    if sheen: I["Sheen Weight"].default_value = sheen
    if emit: I["Emission Color"].default_value = c; I["Emission Strength"].default_value = emit
    if bump or noise:
        n = t.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = bscale; n.inputs["Detail"].default_value = 3; tc = t.nodes.new("ShaderNodeTexCoord"); L(tc.outputs["Object"], n.inputs["Vector"])
        if bump: p = t.nodes.new("ShaderNodeBump"); p.inputs["Strength"].default_value = bump; p.inputs["Distance"].default_value = .003; L(n.outputs[0], p.inputs["Height"]); L(p.outputs[0], I["Normal"])
        if noise:
            r = t.nodes.new("ShaderNodeMapRange"); r.inputs[3].default_value = 1-noise; r.inputs[4].default_value = 1+noise; L(n.outputs[0], r.inputs[0])
            x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "SCALE"; x.inputs[0].default_value = c[:3]; L(r.outputs[0], x.inputs[3]); L(x.outputs[0], I["Base Color"])
    if not (emit or alpha < 1 or trans or bump or noise):
        n = t.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 7; n.inputs["Detail"].default_value = 2; tc = t.nodes.new("ShaderNodeTexCoord"); L(tc.outputs["Object"], n.inputs["Vector"]); r = t.nodes.new("ShaderNodeMapRange"); w = .10 if rough > .15 else .05
        for a_, v_ in ((1, .3), (2, .7), (3, max(.01, rough-w*.6)), (4, min(1, rough+w))): r.inputs[a_].default_value = v_
        L(n.outputs[0], r.inputs[0]); L(r.outputs[0], I["Roughness"])
    _mats[k] = m; return m

_tone = {}
def tone(path):
    """median linear luminance of a picture"""
    if path not in _tone:
        from PIL import Image
        import numpy as np
        with Image.open(path) as im: a = np.asarray(im.convert("RGB").resize((64, 64)), float)/255
        _tone[path] = max(.03, float(np.median((a**2.2)@[.21, .72, .07])))
    return _tone[path]
def weave(m, asset, metres, strength, folds=.3):
    """thread structure of a real cloth, laid along the UVs so that it moves with the garment. metres: size of one UV unit"""
    d = ph_dir(asset); t = nodes(m); b = bsdf(m); I = b.inputs; L = t.links.new
    if not d or not (d/"disp.jpg").exists(): return
    c = t.nodes.new("ShaderNodeTexCoord"); s = t.nodes.new("ShaderNodeMapping"); q = metres/.30; s.inputs["Scale"].default_value = (q, q, q); L(c.outputs["UV"], s.inputs[0])
    def tx(f): n = t.nodes.new("ShaderNodeTexImage"); n.image = image(d/f, True, 1024); L(s.outputs[0], n.inputs[0]); return n.outputs[0]
    bp = t.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength; bp.inputs["Distance"].default_value = .0012; h = tx("disp.jpg"); L(h, bp.inputs["Height"]); N = I["Normal"]
    f = t.nodes.new("ShaderNodeBump"); f.inputs["Strength"].default_value = folds; f.inputs["Distance"].default_value = .012; g = t.nodes.new("ShaderNodeTexNoise"); g.noise_type = "RIDGED_MULTIFRACTAL"; g.inputs["Scale"].default_value = 1; g.inputs["Detail"].default_value = 0; g.inputs["Distortion"].default_value = .6      # soft creases, longer than wide
    s2 = t.nodes.new("ShaderNodeMapping"); s2.inputs["Scale"].default_value = (metres*7, metres*3.2, 1); s2.inputs["Rotation"].default_value = (0, 0, .5); L(c.outputs["UV"], s2.inputs[0]); L(s2.outputs[0], g.inputs["Vector"]); L(g.outputs[0], f.inputs["Height"]); L(f.outputs[0], bp.inputs["Normal"])
    if N.is_linked: L(N.links[0].from_socket, f.inputs["Normal"])
    L(bp.outputs[0], N); mr = t.nodes.new("ShaderNodeMapRange"); mr.inputs[3].default_value = 1-.28*strength; mr.inputs[4].default_value = 1+.16*strength; L(h, mr.inputs[0]); x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "SCALE"; L(mr.outputs[0], x.inputs[3]); B = I["Base Color"]
    if B.is_linked: L(B.links[0].from_socket, x.inputs[0])
    else: x.inputs[0].default_value = B.default_value[:3]
    L(x.outputs[0], B)

def tex_mat(name, diff, nor=None, rough=None, rv=.6, tint=None, alpha=False, nstr=1.0, sat=1.0, scale=None, box=False, coat=0, limit=None, disp=None, depth=.004, flat=False):
    """image based material. box=True: world-space box projection at `scale` metres per tile (no UVs needed)"""
    k = ("tex", name, str(diff), str(tint), alpha, sat, scale, box, rv, flat)
    if k in _mats:
        try: _mats[k].name; return _mats[k]
        except ReferenceError: pass
    m = bpy.data.materials.new(name); t = nodes(m); b = bsdf(m); I = b.inputs; L = t.links.new; vec = None
    if box or scale:
        tc = t.nodes.new("ShaderNodeTexCoord"); mp = t.nodes.new("ShaderNodeMapping"); s = 1/(scale or 1); mp.inputs["Scale"].default_value = (s, s, s)
        L(tc.outputs["Object" if box else "UV"], mp.inputs[0]); vec = mp.outputs[0]
    def tx(p, data=False):
        n = t.nodes.new("ShaderNodeTexImage"); n.image = image(p, data, limit)
        if box: n.projection = "BOX"; n.projection_blend = .15
        if vec: L(vec, n.inputs[0])
        return n
    d = tx(diff); o = d.outputs[0]
    if sat != 1: h = t.nodes.new("ShaderNodeHueSaturation"); h.inputs["Saturation"].default_value = sat; L(o, h.inputs["Color"]); o = h.outputs[0]
    if flat and tint is not None: q = tone(diff); tint = tuple(min(4, c/q) for c in rgb(tint))      # keep the relief of the paint, replace its colour
    if tint is not None:
        x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "MULTIPLY"; x.inputs[1].default_value = rgb(tint); L(o, x.inputs[0]); o = x.outputs[0]
    macro = None
    if box: # stains, sun and years: slow drifts of tone and shine that also hide the repeat of the tile
        c0 = t.nodes.new("ShaderNodeTexCoord"); no = [t.nodes.new("ShaderNodeTexNoise") for _ in range(2)]
        for n_, sc_, dt in zip(no, (.55, 3.1), (1, 2.5)): n_.inputs["Scale"].default_value = sc_; n_.inputs["Detail"].default_value = dt; n_.inputs["Roughness"].default_value = .62; L(c0.outputs["Object"], n_.inputs["Vector"])
        ad = t.nodes.new("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; ad.inputs[1].default_value = .55; L(no[1].outputs[0], ad.inputs[0]); mu = t.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = .45; L(no[0].outputs[0], mu.inputs[0]); L(mu.outputs[0], ad.inputs[2]); macro = ad.outputs[0]
        mr = t.nodes.new("ShaderNodeMapRange"); [setattr(mr.inputs[a_], "default_value", v_) for a_, v_ in ((1, .33), (2, .66), (3, .90 if flat else .80), (4, 1.05 if flat else 1.10))]; L(macro, mr.inputs[0]); x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "SCALE"; L(o, x.inputs[0]); L(mr.outputs[0], x.inputs[3]); o = x.outputs[0]
    L(o, I["Base Color"]); I["Roughness"].default_value = rv; I["Coat Weight"].default_value = coat
    if alpha: L(d.outputs[1], I["Alpha"])
    if rough and os.path.exists(rough):
        r_ = tx(rough, True).outputs[0]
        if macro: q_ = t.nodes.new("ShaderNodeMapRange"); [setattr(q_.inputs[a_], "default_value", v_) for a_, v_ in ((1, .3), (2, .7), (3, .09), (4, -.09))]; L(macro, q_.inputs[0]); z_ = t.nodes.new("ShaderNodeMath"); z_.use_clamp = True; L(r_, z_.inputs[0]); L(q_.outputs[0], z_.inputs[1]); r_ = z_.outputs[0]
        L(r_, I["Roughness"])
    if box and disp and os.path.exists(disp):      # true height map: mortar, grain and chips have real depth
        bp = t.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = min(1, .85*nstr); bp.inputs["Distance"].default_value = depth*(scale or 1); L(tx(disp, True).outputs[0], bp.inputs["Height"]); L(bp.outputs[0], I["Normal"])
    elif nor and os.path.exists(nor):
        n = t.nodes.new("ShaderNodeNormalMap"); n.inputs["Strength"].default_value = nstr; L(tx(nor, True).outputs[0], n.inputs["Color"])
        if not box: L(n.outputs[0], I["Normal"])
        else:   # no height map: use the green channel as bump, orientation independent
            bp = t.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = .25*nstr; bp.inputs["Distance"].default_value = .01; L(n.id_data.links[-1].from_socket, bp.inputs["Height"]); L(bp.outputs[0], I["Normal"])
    _mats[k] = m; return m

def clear(name, ior=1.5, rough=.01, tint=(1, 1, 1)):
    """thin clear glass or water: mirrors by the angle of view and lets light and shadows straight through"""
    if name in _mats:
        try: _mats[name].name; return _mats[name]
        except ReferenceError: pass
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); N = t.nodes.new; o, x, f, a, g = (N("ShaderNode"+n) for n in ("OutputMaterial", "MixShader", "Fresnel", "BsdfTransparent", "BsdfGlossy")); f.inputs[0].default_value = ior; g.inputs["Roughness"].default_value = rough; a.inputs[0].default_value = (*tint, 1)
    L = t.links.new; L(f.outputs[0], x.inputs[0]); L(a.outputs[0], x.inputs[1]); L(g.outputs[0], x.inputs[2]); L(x.outputs[0], o.inputs[0]); _mats[name] = m; return m

def ph_dir(a):
    for r in ("4k", "2k", "1k"):
        d = ASSETS/"ph"/f"{a}_{r}"
        if (d/".ok").exists(): return d
def surf(asset, scale=2.0, fallback=(.5, .5, .5), tint=None, rv=.7, coat=0, sat=1.0, nstr=1.0, paint=None, depth=.004):
    """Poly Haven surface, box mapped; plain colour when the texture is not available (offline)"""
    if paint is not None: fallback = tint = paint
    d = ph_dir(asset)
    if not d or not (d/"diff.jpg").exists(): return mat(asset, fallback, rv, bump=.3, noise=.1, coat=coat)
    return tex_mat(asset, d/"diff.jpg", os.fspath(d/"nor.jpg"), os.fspath(d/"rough.jpg"), rv, tint, box=True, scale=scale, coat=coat, sat=0 if paint is not None else sat, nstr=nstr, disp=os.fspath(d/"disp.jpg"), depth=depth, flat=paint is not None)

# ---------------------------------------------------------------- objects
_col = [None]
def into(c): _col[0] = c
def link(o, parent=None):
    c = _col[0]
    try: c and c.name
    except ReferenceError: c = None
    (c or bpy.context.scene.collection).objects.link(o)
    if parent: o.parent = parent
    return o
def empty(name, loc=(0, 0, 0), parent=None): o = link(bpy.data.objects.new(name, None), parent); o.location = loc; o.empty_display_size = .1; return o
def mesh(name, v, f, m=None, parent=None, smooth=False, uv=None, loc=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(x) for x in v], [], f)
    if m: me.materials.append(m)
    if uv is not None:
        u = me.uv_layers.new(name="UVMap")
        for l in me.loops: u.data[l.index].uv = uv[l.vertex_index]
    me.update()
    if smooth: me.shade_smooth()
    o = link(bpy.data.objects.new(name, me), parent)
    if loc: o.location = loc
    return o
def bevel(o, w=.004, seg=2):
    if w: b = o.modifiers.new("b", "BEVEL"); b.width = w; b.segments = seg; b.limit_method = "ANGLE"; o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=R(40)) if w < .002 else None
    return o
def box(name, size, loc, m, parent=None, bev=.004, rot=None):
    x, y, z = (s/2 for s in size); v = [(a, b, c) for a in (-x, x) for b in (-y, y) for c in (-z, z)]
    o = mesh(name, v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], m, parent, loc=loc)
    if rot: o.rotation_euler = [R(a) for a in rot]
    return bevel(o, min(bev, min(size)*.4)) if bev else o
def cyl(name, r, h, loc, m, parent=None, r2=None, seg=28, axis="Z", bev=.002, caps=True):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=caps, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    if axis != "Z": me.transform(Matrix.Rotation(R(90), 4, "X" if axis == "Y" else "Y"))
    o = link(bpy.data.objects.new(name, me), parent); o.location = loc; me.shade_smooth(); me.set_sharp_from_angle(angle=R(35)); return bevel(o, bev) if bev else o
def ball(name, r, loc, m, parent=None, seg=32, scale=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg//2, radius=r); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m); me.shade_smooth()
    o = link(bpy.data.objects.new(name, me), parent); o.location = loc; o.scale = scale; return o
def torus(name, R0, r, loc, m, parent=None, rot=(0, 0, 0), seg=48, ring=10):
    v, f = [], []
    for i in range(seg):
        a = 2*math.pi*i/seg
        for j in range(ring): b = 2*math.pi*j/ring; v.append(((R0+r*math.cos(b))*math.cos(a), (R0+r*math.cos(b))*math.sin(a), r*math.sin(b))); f.append((i*ring+j, ((i+1) % seg)*ring+j, ((i+1) % seg)*ring+(j+1) % ring, i*ring+(j+1) % ring))
    o = mesh(name, v, f, m, parent, True, loc=loc); o.rotation_euler = [R(a) for a in rot]; return o
def tube(name, pts, r, m, parent=None, closed=False, smooth=True):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 2; cu.resolution_u = 6
    s = cu.splines.new("BEZIER" if smooth else "POLY")
    if smooth:
        s.bezier_points.add(len(pts)-1)
        for b, p in zip(s.bezier_points, pts): b.co = p; b.handle_left_type = b.handle_right_type = "AUTO"
    else:
        s.points.add(len(pts)-1)
        for b, p in zip(s.points, pts): b.co = (*p, 1)
    s.use_cyclic_u = closed; cu.materials.append(m); return link(bpy.data.objects.new(name, cu), parent)
def text(s, size, loc, m, rot=(90, 0, 0), parent=None, align="CENTER", extrude=.0015, width=0):
    cu = bpy.data.curves.new("text", "FONT"); cu.body = s; cu.size = size; cu.align_x = align; cu.align_y = "CENTER"; cu.extrude = extrude; cu.materials.append(m)
    f = os.path.join(bpy.utils.system_resource("DATAFILES") or "", "fonts", "Inter.woff2")
    if os.path.exists(f):
        try: cu.font = bpy.data.fonts.load(f, check_existing=True)
        except RuntimeError: pass
    if width: cu.text_boxes[0].width = width; cu.text_boxes[0].x = -width/2
    o = link(bpy.data.objects.new("text", cu), parent); o.location = loc; o.rotation_euler = [R(a) for a in rot]; return o
def picture(path_or_img, w, h, loc, rot=(90, 0, 0), parent=None, emit=0, rough=.6):
    im = path_or_img if hasattr(path_or_img, "pixels") else image(path_or_img)
    m = bpy.data.materials.new("pic"); t = nodes(m); n = t.nodes.new("ShaderNodeTexImage"); n.image = im; b = bsdf(m); t.links.new(n.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = rough
    if emit: t.links.new(n.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = emit
    o = mesh("pic", [(-w/2, -h/2, 0), (w/2, -h/2, 0), (w/2, h/2, 0), (-w/2, h/2, 0)], [(0, 1, 2, 3)], m, parent, uv=[(0, 0), (1, 0), (1, 1), (0, 1)], loc=loc); o.rotation_euler = [R(a) for a in rot]; return o

def light(kind, loc, power, col=(1, 1, 1), size=1, target=None, parent=None, spot=None, name="light", size_y=None):
    l = bpy.data.lights.new(name, kind); l.energy = power; l.color = rgb(col)
    if kind == "AREA":
        l.size = size
        if size_y: l.shape = "RECTANGLE"; l.size_y = size_y
    elif kind == "SUN": l.angle = size
    else: l.shadow_soft_size = size
    if spot: l.spot_size = R(spot); l.spot_blend = .6
    o = link(bpy.data.objects.new(name, l), parent); o.location = loc
    if target is not None: o.rotation_euler = (Vector(target)-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o
def kelvin(k):
    t = k/100
    r = 1 if t <= 66 else (329.7*(t-60)**-.1332)/255; g = (99.47*math.log(t)-161.12)/255 if t <= 66 else (288.1*(t-60)**-.0755)/255; b = 1 if t >= 66 else 0 if t <= 19 else (138.52*math.log(t-10)-305.04)/255
    return tuple(min(1, max(0, x))**2.2 for x in (r, g, b))

# ---------------------------------------------------------------- Poly Haven models
_models = {}
def model(asset, loc=(0, 0, 0), rot=0, scale=1.0, parent=None, pick=None, name=None, lod=None, size=None, ground=True):
    """instance a Poly Haven model (mesh data shared between copies). pick: substring filter for assets that hold variants.
    size: scale so the tallest dimension equals this many metres"""
    d = ph_dir(asset); k = (asset, pick, lod)
    if not d: return None
    src = _models.get(k)
    try: src and src[0][0].name
    except ReferenceError: src = None
    if not src:
        p = os.fspath(next(d.glob("*.blend")))
        with bpy.data.libraries.load(p) as (s, t):
            n = [x for x in s.objects if (not pick or pick in x) and "geonodes" not in x]
            lods = sorted({x[x.rfind("LOD"):] for x in n if "LOD" in x})
            if lods: want = lods[min(len(lods)-1, 1 if lod is None else lod)]; n = [x for x in n if want in x]
            t.objects = n
        rigjunk = lambda o: o.data.name.startswith(("wdg", "WGT", "MSH_bone")) or o.name.startswith(("wdg", "WGT", "MSH_bone")) or not any(ms.material for ms in o.material_slots)
        obs = [o for o in t.objects if o and o.type == "MESH" and not o.hide_render and not rigjunk(o)]
        for o in t.objects:
            if o and o.type == "MESH":
                for ms in o.material_slots: _limit(ms.material)
        bpy.context.view_layer.update(); src = _models[k] = [(o, o.matrix_world.copy()) for o in obs]
        if not src: return None
    root = empty(name or asset, loc, parent); root.rotation_euler = (0, 0, R(rot)); zs = []
    if size:
        c = [w@Vector(v) for o, w in src for v in o.bound_box]; ext = max(max(p[i] for p in c)-min(p[i] for p in c) for i in range(3)); scale = size/ext
    root.scale = (scale,)*3
    if ground: root.location.z -= scale*min((w@Vector(v)).z for o, w in src for v in o.bound_box)
    for o, w in src:
        n = bpy.data.objects.new(asset, o.data)
        for md in o.modifiers:
            if md.type in ("BEVEL", "WEIGHTED_NORMAL", "EDGE_SPLIT"): pass
        link(n, root); n.matrix_local = w
    return root
def _limit(m):
    if not m or not m.node_tree or m.get("lim"): return
    m["lim"] = 1
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image and n.image.source == "FILE":
            p = bpy.path.abspath(n.image.filepath, library=n.image.library)
            if os.path.exists(p) and not p.lower().endswith((".exr", ".hdr")):
                q = small(p, min(TEX, 1024))
                if q != p: n.image.filepath = q
def bounds(root):
    bpy.context.view_layer.update(); c = [o.matrix_world@Vector(v) for o in [root, *root.children_recursive] if o.type in ("MESH", "CURVE", "FONT") for v in o.bound_box]
    return Vector([min(p[i] for p in c) for i in range(3)]), Vector([max(p[i] for p in c) for i in range(3)])

def scatter_tile(src, n, sx, sy, a, b, tilt=6, z=0, rng=random):
    """bake many small plants into one mesh (one BVH, no overlapping instances)"""
    S = []
    for o in src:
        me = o.data; me.calc_loop_triangles(); nt = len(me.loop_triangles); co = np.empty(len(me.vertices)*3, "f"); me.vertices.foreach_get("co", co); lt = np.empty(nt*3, "i"); me.loop_triangles.foreach_get("loops", lt)
        vi = np.empty(len(me.loops), "i"); me.loops.foreach_get("vertex_index", vi); uv = np.empty(len(me.loops)*2, "f"); me.uv_layers.active.data.foreach_get("uv", uv); S.append((co.reshape(-1, 3), vi[lt], uv.reshape(-1, 2)[lt]))
    Vs, Is, Us, off = [], [], [], 0
    for _ in range(max(1, n)):
        co, ix, uv = rng.choice(S); k = rng.uniform(a, b); m = np.array(Euler((R(rng.uniform(-tilt, tilt)), R(rng.uniform(-tilt, tilt)), rng.uniform(0, 6.283))).to_matrix())
        Vs.append((co*[k, k, k*rng.uniform(.8, 1.1)])@m.T+[rng.uniform(0, sx), rng.uniform(0, sy), z]); Is.append(ix+off); Us.append(uv); off += len(co)
    V = np.concatenate(Vs).astype("f"); I = np.concatenate(Is).astype("i"); n = len(I)//3; me = bpy.data.meshes.new("veg"); me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel()); me.loops.add(len(I)); me.loops.foreach_set("vertex_index", I)
    me.polygons.add(n); me.polygons.foreach_set("loop_start", np.arange(0, 3*n, 3, dtype="i")); u = me.uv_layers.new(name=src[0].data.uv_layers.active.name); u.data.foreach_set("uv", np.concatenate(Us).ravel().astype("f")); me.materials.append(src[0].data.materials[0]); me.update(calc_edges=True); me.shade_smooth(); return me

def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True); _mats.clear(); _models.clear(); _col[0] = None
    s = bpy.context.scene
    if not s.world: s.world = bpy.data.worlds.new("w")
    return s
def save(path):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = f"{path}.{os.getpid()}.blend"; bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=False, check_existing=False); os.replace(tmp, path)
    for e in ("1",):
        if os.path.exists(tmp+e): os.remove(tmp+e)

def boot_mpfb():
    """load MPFB from the asset cache as an extension of a private repository (no symlinks: works on Windows)"""
    import addon_utils
    pr = bpy.context.preferences.extensions.repos; d = os.fspath(ASSETS/"ext")
    if not any(r.module == "cine" for r in pr):
        r = pr.new(name="cine", module="cine"); r.use_custom_directory = True; r.custom_directory = d; r.enabled = True
    if not addon_utils.enable("bl_ext.cine.mpfb", default_set=True): raise RuntimeError("could not load the MPFB character builder")
    import importlib
    b = "bl_ext.cine.mpfb.services."
    return importlib.import_module(b+"humanservice").HumanService, importlib.import_module(b+"targetservice").TargetService
