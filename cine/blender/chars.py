"""Character baker: a cast recipe -> one cached .blend (rigged body, fitted wardrobe, 74 face shapes, eye bones)."""
import glob, hashlib, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
import kit, skin, strands
from kit import mat, tex_mat, rgb, R
from cine.config import ASSETS, CACHE
REV = 27
MH = ASSETS/"mh"
HAIR = dict(short="short02", crew="short01", side="short04", neat="short03", messy="cortu_short_messy_hair", afro="afro01", bob="bob01", bangs="toigo_blunt_bob_with_bangs", long="long01", straight="culturalibre_hair_01",
            ponytail="ponytail01", bun="rehmanpolanski_hair_bun_brown", braid="braid01", braids="elvs_double_mh_braid", french="elvs_french_braid_variation", shag="culturalibre_hair_05", curls="cortu_strawberry_cloud_hair", swept="culturalibre_hair_02", bob2="toigo_curled_under_bob")
TOPS = dict(tshirt="toigo_basic_tucked_t-shirt", polo="namuhekam_male_polo_shirt", sweater="toigo_fisherman_sweater")
PANTS = dict(slacks="toigo_wool_pants", jeans="toigo_wool_pants", cargo="cortu_cargo_pants")
SUITS = dict(tee_jeans="male_casualsuit04", longsleeve_jeans="male_casualsuit02", stripes_jeans="male_casualsuit03", jacket_jeans="male_casualsuit05", denim="male_casualsuit01", plain_jeans="male_casualsuit06",
             girl_tee_jeans="female_casualsuit01", blouse_skirt="female_elegantsuit01", suit="male_elegantsuit01", suit2="toigo_male_suit_3", suit3="toigo_male_suit_tie_", bowtie="toigo_suit_with_jacket_and_bowtie",
             suit_f="toigo_female_double-", suit_f2="toigo_female_suit_2", overalls="male_worksuit01", track="female_sportsuit01", dress="toigo_shift_dress")
SHOES = dict(brown="shoes01", boots="shoes02", black="shoes03", loafers="shoes04", sneakers="shoes05", trainers="shoes06")
GLASSES = dict(yes="spamrakuen_tbm_glasses_frames_01", square="spamrakuen_tbm_glasses_frames_01", round="toigo_round_glasses_leopard", thin="kwnet_at_optical_glasses", library="frankyaye_glasses_library_male")
SKIN = dict(fair=("caucasian", (1, .96, .93)), light=("caucasian", (.93, .85, .79)), tan=("caucasian", (.70, .56, .46)), olive=("caucasian", (.80, .69, .56)), brown=("caucasian", (.47, .335, .25)), asian=("asian", (.95, .88, .80)), dark=("african", (1, 1, 1)), deep=("african", (.7, .66, .62)))
RACE = dict(caucasian=(.05, .9, .05), asian=(.9, .05, .05), african=(.05, .05, .9), indian=(.35, .5, .15), latino=(.4, .45, .15), mixed=(.33, .34, .33))

def find(cat, name):
    d = MH/cat; c = [d/name] if (d/name).is_dir() else sorted(d.glob(name+"*"))
    if not c: raise SystemExit(f"@@fatal character part '{name}' not found in {cat}")
    return os.fspath(sorted(c[0].glob("*.mhclo"))[0])

def mhmat(clo):
    """textures of an asset: dict(diffuse, normal, transparent)"""
    d = os.path.dirname(clo); f = glob.glob(glob.escape(d)+"/*.mhmat"); o = {}
    for l in open(clo, encoding="utf-8", errors="replace"):
        if l.startswith("material "): f = [os.path.join(d, l.split(None, 1)[1].strip())]+f; break
    for p in f:
        if not os.path.exists(p): continue
        for l in open(p, encoding="utf-8", errors="replace"):
            w = l.split(None, 1)
            if len(w) == 2 and w[0] in ("diffuseTexture", "normalmapTexture", "bumpmapTexture"):
                q = os.path.normpath(os.path.join(os.path.dirname(p), w[1].strip().replace("\\", "/")))
                if os.path.exists(q): o.setdefault(w[0][:4], q)
            if w and w[0] == "diffuseColor" and len(w) > 1: o["col"] = tuple(float(x) for x in w[1].split()[:3])
        break
    return o

def mapping(clo, nverts):
    """mhclo vertex mapping -> (idx (n,3), weight (n,3))"""
    I, W, on = [], [], False
    for l in open(clo, encoding="utf-8", errors="replace"):
        w = l.split()
        if not w: continue
        if w[0] == "verts": on = True; continue
        if not on: continue
        try: v = [float(x) for x in w]
        except ValueError:
            if I: break
            continue
        if len(v) == 1: I.append((int(v[0]),)*3); W.append((1, 0, 0))
        elif len(v) >= 6: I.append(tuple(int(x) for x in v[:3])); W.append(v[3:6])
        if len(I) == nverts: break
    return np.array(I), np.array(W, float)

def target(path, n):
    D = np.zeros((n, 3))
    for l in open(path):
        w = l.split()
        if len(w) == 4 and w[0].isdigit(): x, y, z = map(float, w[1:]); D[int(w[0])] = (x*.1, -z*.1, y*.1)
    return D

def recolor(path, top=None, trim=None, bottom=None, kind=None):
    """repaint the shirt part of the MakeHuman 'casual suit' atlases; also removes the project logo"""
    from PIL import Image
    if not (top or trim or bottom): top = "#3b5f8f"
    h = hashlib.sha1(f"{path}{top}{trim}{bottom}{kit.TEX}r2".encode()).hexdigest()[:12]; out = CACHE/"tex"/f"suit_{h}.png"
    if out.exists(): return os.fspath(out)
    im = Image.open(path).convert("RGB"); im.thumbnail((kit.TEX, kit.TEX)); A = np.asarray(im).astype(float)/255; H, W, _ = A.shape
    y, x = np.mgrid[0:H, 0:W]; y = y/H; x = x/W; g = lambda c: np.array(rgb(c))**(1/2.2)
    sleeve = (x > .775) & ((y < .41) if "suit04" in path else (y > .55) if "female_casualsuit01" in path else True); shirt = (y < (.43 if "female" in path else .405)) | sleeve
    lum = A.mean(2, keepdims=True); orange = (A[..., 0] > A[..., 2]+.12) & shirt; logo = (y < .32) & (y > .08) & (abs(x-(.58 if "male_c" in path and "female" not in path else .79)) < .12)
    if top: base = lum[shirt & ~orange & ~logo]; m = np.median(base) if len(base) else .35; k = np.clip(.75+.25*lum/m, .7, 1.2); A = np.where(shirt[..., None], g(top)*np.where(logo[..., None], 1, k), A)
    if trim or top: A = np.where((orange & ~logo)[..., None], g(trim or top)*np.clip(.6+.8*lum, .6, 1.2), A)
    if bottom: j = ~shirt; m = max(.05, np.median(lum[j])); A = np.where(j[..., None], np.clip(g(bottom)*(lum/m)**.8, 0, 1), A)
    out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_name(f"{os.getpid()}{out.name}"); Image.fromarray((np.clip(A, 0, 1)*255).astype("u1")).save(tmp); os.replace(tmp, out); return os.fspath(out)

def cloth_mat(clo, tint=None, pattern=None, tint2=None, limit=None, atlas=None, nstr=1.0):
    t = mhmat(clo); name = os.path.basename(clo)[:-6]; d = atlas or t.get("diff")
    if not d: m = mat(name, tint or t.get("col", (.3, .3, .32)), .85, sheen=.15, bump=.15, bscale=900)
    else:
        tn = None
        if tint and not atlas:   # keep the fabric's shading, replace its colour
            from PIL import Image
            with Image.open(d) as im: a = np.asarray(im.convert("RGBA").resize((64, 64))).astype(float)/255; a = a[a[..., 3] > .5] if (a[..., 3] > .5).any() else a.reshape(-1, 4); L = max(.03, float(np.median((a[:, :3]**2.2)@[.21, .72, .07])))
            tn = tuple(min(12, c/L) for c in rgb(tint))
        m = tex_mat(name+str(tint), d, t.get("norm"), rv=.82, tint=tn, sat=0 if tn else 1, nstr=nstr, limit=limit); kit.bsdf(m).inputs["Sheen Weight"].default_value = .12
    if pattern: _pattern(m, pattern, tint2 or "#e8e4d8")
    return m
def _pattern(m, kind, col):
    t = kit.nodes(m); b = kit.bsdf(m); L = t.links.new; I = b.inputs["Base Color"]; src = I.links[0].from_socket if I.links else None; N = t.nodes.new
    tc = N("ShaderNodeTexCoord"); sx = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sx.inputs[0])
    def band(sock, freq, duty):
        a = N("ShaderNodeMath"); a.operation = "MULTIPLY"; a.inputs[1].default_value = freq; L(sock, a.inputs[0]); f = N("ShaderNodeMath"); f.operation = "FRACT"; L(a.outputs[0], f.inputs[0]); c = N("ShaderNodeMath"); c.operation = "LESS_THAN"; c.inputs[1].default_value = duty; L(f.outputs[0], c.inputs[0]); return c.outputs[0]
    if kind == "stripes": f = band(sx.outputs[2], 16, .42)
    else:
        a, c = band(sx.outputs[2], 13, .35), band(sx.outputs[0], 13, .35); s = N("ShaderNodeMath"); s.operation = "ADD"; L(a, s.inputs[0]); L(c, s.inputs[1]); h = N("ShaderNodeMath"); h.operation = "MULTIPLY"; h.inputs[1].default_value = .42; L(s.outputs[0], h.inputs[0]); f = h.outputs[0]
    x = N("ShaderNodeMix"); x.data_type = "RGBA"; L(f, x.inputs[0]); x.inputs[7].default_value = (*rgb(col), 1)
    if src: L(src, x.inputs[6])
    else: x.inputs[6].default_value = I.default_value
    L(x.outputs[2], I)

def together(v, d, on, most=False):
    """hems are folded over: move both layers the same way (outwards, by the average or by the largest step nearby) so that they do not cross"""
    d = d.copy(); I = np.nonzero(on)[0]; q = v[I]
    if not len(I): return d
    c = (q.min(0)+q.max(0))/2; r = q-c; r[:, 2] = 0; r /= np.maximum(1e-6, np.linalg.norm(r, axis=1))[:, None]; m = np.maximum(0, (d[I]*r).sum(1)) if most else np.linalg.norm(d[I], axis=1); near = np.linalg.norm(q[:, None]-q[None], axis=2) < .035
    m = np.where(near, m[None], 0).max(1) if most else m; m = (near*m[None]).sum(1)/near.sum(1); d[I] = r*m[:, None]; return d
def under(h, cloth, co, n):
    """skin that lies close under a garment on every side can never be seen, but would push through where a knee or an elbow bends"""
    from mathutils.bvhtree import BVHTree
    T = [BVHTree.FromPolygons([v.co for v in o.data.vertices], [p.vertices[:] for p in o.data.polygons]) for o in cloth]; hid = np.zeros(n, bool); h.data.update()
    for v in h.data.vertices[:13380]:
        p = Vector(co[v.index]); q = v.normal
        for t in T:
            r = t.ray_cast(p-q*.004, q, .034)
            if r[0] is not None: hid[v.index] = True; break
    E = np.array([e.vertices[:] for e in h.data.edges])
    for _ in range(3):      # keep a margin inside collars, cuffs and hems
        open_ = ~hid; x = open_[E[:, 0]] | open_[E[:, 1]]; hid[E[x].ravel()] = False
    return hid
def skin_mat(rec, age, female):
    tone = rec.get("skin", "light"); base, tint = SKIN.get(tone, SKIN["light"]); a = "young" if age < 38 else "middleage" if age < 60 else "old"; d = MH/"skins"/f"{a}_{base}_{'female' if female or age < 16 else 'male'}"; dark = tone in ("dark", "deep", "brown")
    f = next(p for p in sorted(d.glob("*.png")))      # (the male photographs have a shaved beard: no good for a boy)
    if a == "young" and base == "caucasian" and tone != "brown": tint = tuple(x*y for x, y in zip(tint, (1, .94, .88)))
    seed = int(hashlib.sha1(json.dumps(rec, sort_keys=True).encode()).hexdigest()[:6], 16); num = lambda k, v: float(rec.get(k, v))
    col, det = skin.bake(f, tint, age, female, num("freckles", .35 if tone == "fair" and age < 30 else 0), num("stubble", 0 if female or age < 19 else .30), num("blush", 1), seed, 1024 if kit.TEX <= 512 else 2048, dark)
    m = tex_mat("skin", col, rv=.5, limit=2048); t = kit.nodes(m); b = kit.bsdf(m); I = b.inputs; N = t.nodes.new; L = t.links.new
    try: b.subsurface_method = "RANDOM_WALK_SKIN" if kit.TEX >= 4096 else "RANDOM_WALK"
    except TypeError: pass
    I["Subsurface Weight"].default_value = .75; I["Subsurface Radius"].default_value = (1, .34, .18) if not dark else (1, .42, .26); I["Subsurface Scale"].default_value = .0042 if not dark else .0028; I["Specular IOR Level"].default_value = .46; I["Sheen Weight"].default_value = .06; I["Sheen Roughness"].default_value = .35      # peach fuzz
    q = N("ShaderNodeTexImage"); q.image = kit.image(det, True, 2048); x = N("ShaderNodeSeparateColor"); L(q.outputs[0], x.inputs[0]); L(x.outputs[0], I["Roughness"]); tc = N("ShaderNodeTexCoord")
    p = None
    if kit.TEX >= 2048:      # single pores, tied to the skin itself so that they never crawl
        v = N("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 1500; v.feature = "SMOOTH_F1"; L(tc.outputs["UV"], v.inputs["Vector"]); p = N("ShaderNodeBump"); p.inputs["Strength"].default_value = .30 if age < 14 else .46 if age < 45 else .6; p.inputs["Distance"].default_value = .0004; L(v.outputs["Distance"], p.inputs["Height"])
    p2 = N("ShaderNodeBump"); p2.inputs["Strength"].default_value = .6 if age < 14 else .85 if age < 45 else 1; p2.inputs["Distance"].default_value = .0022; L(x.outputs[1], p2.inputs["Height"]); p and L(p.outputs[0], p2.inputs["Normal"]); L(p2.outputs[0], I["Normal"]); return m

def hair_mat(clo, color):
    t = mhmat(clo); m = tex_mat("hair", t["diff"], rv=.55, alpha=True, limit=kit.TEX); b = kit.bsdf(m); T = kit.nodes(m); L = T.links.new
    if color:
        from PIL import Image
        with Image.open(t["diff"]) as im: a = np.asarray(im.convert("RGBA").resize((128, 128))).astype(float)/255; a = a[a[..., 3] > .5]; lu = max(.004, float(np.median((a[:, :3]**2.2)@[.21, .72, .07])))
        d = next(n for n in T.nodes if n.type == "TEX_IMAGE"); bw = T.nodes.new("ShaderNodeRGBToBW"); L(d.outputs[0], bw.inputs[0]); k = T.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY_ADD"; k.inputs[1].default_value = .75/lu; k.inputs[2].default_value = .25; L(bw.outputs[0], k.inputs[0])
        c = T.nodes.new("ShaderNodeMath"); c.operation = "MINIMUM"; c.inputs[1].default_value = 3.2; L(k.outputs[0], c.inputs[0]); v = T.nodes.new("ShaderNodeVectorMath"); v.operation = "SCALE"; v.inputs[0].default_value = rgb(color); L(c.outputs[0], v.inputs[3]); L(v.outputs[0], b.inputs["Base Color"])
    b.inputs["Specular IOR Level"].default_value = .35; b.inputs["Sheen Weight"].default_value = .1
    return m

def glass_mat(clo, col):
    if "toigo_round" in str(clo):      # its lenses are tinted at the top: plain frame colour, and clear glass wherever the UV map holds a lens
        m = mat("frames", col or "#3b2413", .25, coat=.5); t = m.node_tree; b = kit.bsdf(m); uv = t.nodes.new("ShaderNodeUVMap"); q = t.nodes.new("ShaderNodeSeparateXYZ"); r = t.nodes.new("ShaderNodeMapRange")
        r.inputs[1].default_value = .675; r.inputs[2].default_value = .685; r.inputs[3].default_value = 1; r.inputs[4].default_value = .04; t.links.new(uv.outputs[0], q.inputs[0]); t.links.new(q.outputs[1], r.inputs[0]); t.links.new(r.outputs[0], b.inputs["Alpha"]); return m
    d = mhmat(clo).get("diff")
    if not d or col: return mat("frames", col or "#15120f", .25, coat=.5)
    m = tex_mat("frames", d, rv=.2, alpha=True, coat=.5, limit=512); t = m.node_tree      # solid frame, almost clear lenses
    for l in [l for l in t.links if l.to_socket.name == "Alpha"]: r = t.nodes.new("ShaderNodeMapRange"); r.inputs[1].default_value = .90; r.inputs[2].default_value = .99; r.inputs[3].default_value = .05; q, w = l.from_socket, l.to_socket; t.links.new(q, r.inputs[0]); t.links.new(r.outputs[0], w)
    return m

def eye_mats(color):
    """iris and sclera: calmer colour, soft edge between them, moist surface"""
    f = MH/"eyes"/"materials"/f"{color}_eye.png"
    if not f.exists(): f = MH/"eyes"/"materials"/"brown_eye.png"
    m = tex_mat("eye", os.fspath(f), rv=.28, limit=1024, sat=.80, tint=(.92, .87, .85)); b = kit.bsdf(m); I = b.inputs
    t = m.node_tree; l = I["Base Color"].links[0].from_socket; g = t.nodes.new("ShaderNodeGamma"); g.inputs[1].default_value = .72 if color in ("brown", "brownlight") else .82; t.links.new(l, g.inputs[0]); x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "SCALE"; x.inputs[3].default_value = 1.12; t.links.new(g.outputs[0], x.inputs[0]); t.links.new(x.outputs[0], I["Base Color"])
    I["Subsurface Weight"].default_value = .12; I["Subsurface Radius"].default_value = (1, .5, .4); I["Subsurface Scale"].default_value = .002; return m
def shells(o):
    """-> for every face of the eyes: 1 on the outer shell (which the texture leaves empty), 0 on the ball inside"""
    me = o.data; uv = np.empty(len(me.loops)*2); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2); par = list(range(len(me.vertices)))
    def root(i):
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for e in me.edges: a, b = root(e.vertices[0]), root(e.vertices[1]); par[a] = b
    v = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", v); y = v.reshape(-1, 3)[:, 1]; G = {}
    for i in range(len(par)): G.setdefault(root(i), []).append(i)
    front = {k: y[g].min() for k, g in G.items()}; side = {k: v.reshape(-1, 3)[g, 0].mean() > 0 for k, g in G.items()}; outer = {min((k for k in G if side[k] == sd), key=lambda k: front[k]) for sd in (True, False) if any(side[k] == sd for k in G)} if len(G) >= 4 else set()
    return [int(root(p.vertices[0]) in outer) for p in me.polygons]

STRANDS = dict(short=(.040, .0022, 1), crew=(.022, .0016, 1), side=(.055, .0024, 1), neat=(.050, .0022, .9), messy=(.075, .0030, 1.3), afro=(.030, .0060, 3.2), bob=(.11, .0026, .9), bangs=(.11, .0024, .8), long=(.13, .0028, 1), straight=(.14, .0024, .8), ponytail=(.10, .0022, .9),
               bun=(.08, .0022, 1), braid=(.05, .0022, 1), braids=(.05, .0022, 1), french=(.05, .0022, 1), shag=(.075, .0028, 1.2), curls=(.045, .0045, 2.4), swept=(.055, .0024, 1.1), bob2=(.11, .0026, .9))
LOOSE = {"ponytail", "long", "straight", "braid", "braids", "french", "bob", "bob2", "bangs", "curls", "shag"}
def strands_color(hc, grey, o):
    """colour of a single hair: dyed or named, else the average of the hair texture"""
    if hc or grey: c = np.array(rgb(hc or "#8d8982"))
    else:
        from PIL import Image
        t = next(n.image for n in o.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE")
        with Image.open(bpy.path.abspath(t.filepath)) as im: a = np.asarray(im.convert("RGBA").resize((96, 96)), float)/255
        c = np.median(a[a[..., 3] > .5][:, :3]**2.2, 0)
    m = c.mean(); return np.clip(m+(c-m)*.86, .004, .8)
def add_strands(o, rec, rig, color, grey):
    """grow curves over the hair mesh; the mesh stays underneath as the dense, darker mass of hair"""
    tex = next((n.image for n in o.data.materials[0].node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None); n = {512: 9000, 1024: 24000, 2048: 38000}.get(kit.TEX, 52000)
    if not tex or not o.data.uv_layers: return None
    ln, lift, fz = STRANDS.get(rec.get("hair", "short"), (.07, .0025, 1)); long = rec.get("hair") in ("bob", "bangs", "long", "straight", "ponytail", "bob2", "braids", "braid", "french"); n = int(n*(1.35 if long else 1))
    X, W, rnd, tri, bary = strands.grow(o, bpy.path.abspath(tex.filepath), n, ln, (0, rig["eye_y"]+.09, rig["eye_z"]+.02), lift=lift, frizz=.0011*fz, radius=.00012*(24000/max(n, 9000))**.35)
    h = strands.curves("HAIR", X, W, rnd, strands.material(color, grey)); h["role"] = "strands"; bpy.context.scene.collection.objects.link(h); T = [n_ for n_ in o.data.materials[0].node_tree.nodes if n_.type == "BSDF_PRINCIPLED"][0].inputs
    T["Roughness"].default_value = .7; T["Specular IOR Level"].default_value = .15; T["Sheen Weight"].default_value = 0; g = o.vertex_groups.get("head"); w = [next((q.weight for q in v.groups if g and q.group == g.index), 0)/max(1e-6, sum(q.weight for q in v.groups)) for v in o.data.vertices]
    if np.mean(w) > .985: strands.to_bone(h, rig, "head")
    else: strands.to_surface(h, o, rig, tri, bary)
    return h

def key(rec): return hashlib.sha1(json.dumps([REV, rec, kit.TEX], sort_keys=True).encode()).hexdigest()[:16]
def path(rec): return os.fspath(CACHE/"chars"/f"{key(rec)}.blend")

def outside(v, under, gap=.007):
    """push the lower part of a top clear of the trousers underneath"""
    from mathutils.bvhtree import BVHTree
    me = under.data; me.update(); P = [p.co.copy() for p in me.vertices]; t = BVHTree.FromPolygons(P, [tuple(p.vertices) for p in me.polygons]); top = max(p.z for p in P); v = v.copy(); c = np.array([(p.x, p.y) for p in P if p.z > top-.12]).mean(0)
    for i in np.nonzero(v[:, 2] < top+.01)[0]:
        q = Vector(v[i]); d = Vector((q.x-c[0], q.y-c[1], 0))
        if d.length < .03 or abs(d.x) > .30: continue
        d.normalize(); hit = t.ray_cast(q+d*.25, -d, .5)      # outermost layer of the trousers along the ray from the hip axis
        if hit[0] is not None:
            r = (hit[0]-Vector((c[0], c[1], q.z))).dot(d)+gap; a = (q-Vector((c[0], c[1], q.z))).dot(d)
            if a < r and r-a < .05: v[i, :2] += np.array((d.x, d.y))*(r-a)
    return v

def weave(o, asset):
    """give a garment the threads of a real cloth at their true size"""
    me = o.data; me.calc_loop_triangles(); uv = np.empty(len(me.loops)*2); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2); co = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3); n = len(me.loop_triangles); l = np.empty(n*3, int); me.loop_triangles.foreach_get("loops", l); v = np.empty(n*3, int); me.loop_triangles.foreach_get("vertices", v)
    U, P = uv[l.reshape(-1, 3)], co[v.reshape(-1, 3)]; a, b = U[:, 1]-U[:, 0], U[:, 2]-U[:, 0]; k = float(np.sqrt(np.linalg.norm(np.cross(P[:, 1]-P[:, 0], P[:, 2]-P[:, 0]), axis=1).sum()/max(1e-9, np.abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0]).sum())))
    for m in me.materials: kit.weave(m, asset, k, .9 if kit.TEX >= 2048 else .5, .34 if asset == "cotton_jersey" else .22)

def sparse(o, k):
    """thinner eyelashes: scales their opacity"""
    for m in o.data.materials:
        t = m.node_tree; a = kit.bsdf(m).inputs["Alpha"]
        if a.is_linked: x = t.nodes.new("ShaderNodeMath"); x.operation = "MULTIPLY"; x.inputs[1].default_value = k; t.links.new(a.links[0].from_socket, x.inputs[0]); t.links.new(x.outputs[0], a)

def shorten(o, body, k):
    """draw eyelashes back towards the lid: the stock mesh looks like stage make-up"""
    from mathutils.bvhtree import BVHTree
    n = len(body.data.vertices); q = body.shape_key_add(name="tmp", from_mix=True); co = np.empty(n*3); q.data.foreach_get("co", co); body.shape_key_remove(q); co = co.reshape(-1, 3)
    t = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(p.vertices) for p in body.data.polygons if max(p.vertices) < 13380])
    for v in o.data.vertices:
        s = t.find_nearest(v.co)[0]
        if s is not None and (v.co-s).length < .03: v.co = s+(v.co-s)*k

def build(rec):
    """rec: gender(0 f..1 m), age, height, weight, muscle, race, skin, hair, haircolor, eyes, brows, outfit|top+bottom, colours, shoes, glasses"""
    out = path(rec)
    if os.path.exists(out): return out
    kit.fresh(); H, T = kit.boot_mpfb(); g = lambda k, d=None: rec.get(k, d); age = float(g("age", 30)); fem = float(g("gender", .5)) < .5
    M = T.get_default_macro_info_dict(); ag = .1875*age/10 if age < 10 else .1875+(age-10)*.0125 if age < 16 else .1875+(age-10)/15*.3125 if age < 25 else .5+min(1, (age-25)/65)*.5
    M.update(gender=float(g("gender", .5)), age=ag, muscle=float(g("muscle", .5)), weight=float(g("weight", .5)), height=float(g("height", .5)), proportions=float(g("proportions", .6)))
    r = RACE.get(g("race", "caucasian"), RACE["mixed"]); M["race"] = dict(asian=r[0], caucasian=r[1], african=r[2])
    if "cupsize" in M: M["cupsize"], M["firmness"] = (.0, .5) if age < 14 else (.3, .6)
    h = H.create_human(macro_detail_dict=M); td = ASSETS/"ext"/"mpfb"/"data"/"targets"
    for tn, w in (g("shape") or {}).items():      # any MakeHuman detail target, e.g. nose/nose-scale-horiz-incr
        p = glob.glob(os.fspath(td/(tn+".target*")))
        if p: T.load_target(h, p[0], weight=float(w), name=os.path.basename(tn))
    rig = H.add_builtin_rig(h, "game_engine"); parts = []
    def add(cat, name, typ, m, role):
        clo = find(cat, name); o = H.add_mhclo_asset(clo, h, asset_type=typ, subdiv_levels=0); o.data.materials.clear(); o.data.materials.append(m(clo) if callable(m) else m)
        for p in o.data.polygons: p.material_index = 0
        o["role"] = role; o["clo"] = clo; parts.append(o); return o
    eyes = add("eyes", "high-poly", "Eyes", lambda c: eye_mats(g("eyes", "brown")), "eyes"); eyes.data.materials.append(kit.clear("wglass_cornea", 1.40, .015))
    for p, q in zip(eyes.data.polygons, shells(eyes)): p.material_index = q
    hc = g("haircolor"); grey = age > 55 and not hc
    browc = g("browcolor", hc or ("#77716a" if grey else "#1c120b"))
    add("eyebrows", f"eyebrow{int(g('brows', 1)):03d}", "Eyebrows", lambda c: hair_mat(c, browc), "face"); add("eyelashes", "eyelashes02", "Eyelashes", lambda c: hair_mat(c, "#0a0706" if fem and age > 14 else "#1d130d"), "face"); shorten(parts[-1], h, .72 if fem and age > 14 else .55 if fem else .42); sparse(parts[-1], .75 if fem and age > 14 else .5)
    add("teeth", "teeth_base", "Teeth", lambda c: tex_mat("teeth", mhmat(c)["diff"], rv=.25, coat=.4, limit=512, tint=(1.15, 1.08, .96)), "face"); add("tongue", "tongue01", "Tongue", lambda c: tex_mat("tongue", mhmat(c)["diff"], rv=.35, coat=.3, limit=512), "face")
    if g("hair", "short") not in ("none", "bald"): add("hair", HAIR.get(g("hair", "short"), g("hair", "short")), "Hair", lambda c: hair_mat(c, hc or ("#8d8982" if grey else None)), "hair")
    if g("outfit"):
        n = SUITS.get(g("outfit"), g("outfit")); atlas = "casualsuit04" in n or "casualsuit02" in n or n == "female_casualsuit01"
        add("clothes", n, "Clothes", lambda c: cloth_mat(c, None if atlas else g("topcolor"), g("pattern"), g("patterncolor"), atlas=recolor(mhmat(c)["diff"], g("topcolor"), g("trim"), g("bottomcolor")) if atlas else None), "cloth")
    else:
        add("clothes", PANTS.get(g("bottom", "slacks"), g("bottom", "slacks")), "Clothes", lambda c: cloth_mat(c, g("bottomcolor", "denim")), "cloth")
        add("clothes", TOPS.get(g("top", "tshirt"), g("top", "tshirt")), "Clothes", lambda c: cloth_mat(c, g("topcolor", "blue"), g("pattern"), g("patterncolor")), "cloth")
        o = parts[-1]; nv = len(o.data.vertices); v = np.empty(nv*3); o.data.vertices.foreach_get("co", v); v = v.reshape(-1, 3); nn = np.empty(nv*3); o.data.vertices.foreach_get("normal", nn); nn = nn.reshape(-1, 3)
        tall = np.ptp(v[:, 2]); z0 = v[:, 2].min(); w = np.clip((z0+.45*tall-v[:, 2])/(.45*tall), 0, 1); arm = np.abs(v[:, 0]) > np.abs(v[w > .5][:, 0]).max()+.02; w[arm] = 0; v += together(v, nn*(.0015+.011*np.minimum(1, w*2.2))[:, None], w > 0); v[:, 2] -= .13*tall*np.clip(w*1.5-.5, 0, 1); v = v+together(v, outside(v, parts[-2])-v, w > 0, True); o.data.vertices.foreach_set("co", v.ravel()); body = ~(np.abs(v[:, 0]) > .30); hem = np.sort(v[body, 2])[max(1, int(body.sum()*.02))]
        bm = bmesh.new(); bm.from_mesh(parts[-2].data); bmesh.ops.delete(bm, geom=[q for q in bm.verts if q.co.z > hem+.11], context="VERTS"); bm.to_mesh(parts[-2].data); bm.free()      # hidden waistband and pockets
    shoes = add("clothes", SHOES.get(g("shoes", "sneakers"), g("shoes", "sneakers")), "Clothes", lambda c: cloth_mat(c, g("shoecolor")), "shoes")
    hem = min(v.co.z for o in parts if o["role"] == "cloth" for v in o.data.vertices)+.03      # trouser legs hang over the shoes: what is inside them would only poke through
    if hem < max(v.co.z for v in shoes.data.vertices): bm = bmesh.new(); bm.from_mesh(shoes.data); bmesh.ops.delete(bm, geom=[q for q in bm.verts if q.co.z > hem], context="VERTS"); bm.to_mesh(shoes.data); bm.free()
    if kit.TEX >= 1024:
        for o in parts:
            if o["role"] == "cloth" and "sweater" not in o.name: weave(o, "denim_fabric" if g("bottom") == "jeans" and "pants" in o.name or g("outfit") == "denim" else "poly_wool_herringbone" if "pants" in o.name and g("bottom", "slacks") == "slacks" or "suit" in g("outfit", "") else "cotton_jersey")
    if g("glasses"): add("clothes", GLASSES.get(g("glasses"), g("glasses")), "Clothes", lambda c: glass_mat(c, g("glassescolor")), "glasses")
    if g("hat"): add("clothes", {"fedora": "fedora01"}.get(g("hat"), g("hat")), "Clothes", lambda c: cloth_mat(c, g("hatcolor")), "hair")
    h.data.materials.clear(); h.data.materials.append(skin_mat(rec, age, fem))
    for p in h.data.polygons: p.material_index = 0
    # --- flatten: macro shape keys -> basis, drop helper and covered vertices
    n = len(h.data.vertices); k = h.shape_key_add(name="mix", from_mix=True); co = np.empty(n*3); k.data.foreach_get("co", co); co = co.reshape(-1, 3); h.shape_key_clear(); h.data.vertices.foreach_set("co", co.ravel())
    dead = np.zeros(n, bool); dead[13380:] = True; dg = {v.index for v in h.vertex_groups if v.name.startswith("Delete")}
    for v in h.data.vertices:
        if any(q.group in dg for q in v.groups): dead[v.index] = True
    dead |= under(h, [o for o in parts if o["role"] == "cloth"], co, n)
    hip = {v.index: v.name for v in h.vertex_groups if v.name == "pelvis" or v.name.startswith("thigh_")}; low = rig.data.bones["pelvis"].head_local.z-.17*np.ptp(co[:13380, 2])      # hips and upper thighs are always dressed: no body there at all
    for v in h.data.vertices[:13380]:
        if co[v.index, 2] > low and sum(q.weight for q in v.groups if q.group in hip) > .4: dead[v.index] = True
    for md in list(h.modifiers):
        if md.type in ("MASK", "SUBSURF"): h.modifiers.remove(md)
    eb = np.array([co[i] for i in range(n)])  # base coordinates incl. helpers
    head = (eb[:13380, 2].max()-rig.data.bones["head"].head_local.z)
    # --- face shapes: numpy deltas on the base mesh, carried to brows/lashes/teeth/tongue by their mhclo binding
    scale = head/.205; files = sorted((MH/"targets"/"faceunits").glob("*.target"))+sorted((MH/"targets"/"visemes").glob("*.target")); shapes = {}
    for f in files:
        nm = f.stem
        if f.parent.name == "visemes": nm = "V%02d" % int(nm.rsplit("_", 1)[1])
        shapes[nm] = target(f, n)*scale
    def keys(o, idx, deltas):
        m = len(o.data.vertices); b = np.empty(m*3); o.data.vertices.foreach_get("co", b); o.shape_key_add(name="Basis")
        for nm, D in deltas:
            if np.abs(D).max() < 2e-5: continue
            s = o.shape_key_add(name=nm); s.data.foreach_set("co", b+D.ravel()); s.value = 0
    keep = np.nonzero(~dead)[0]; bm = bmesh.new(); bm.from_mesh(h.data); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(dead)[0]], context="VERTS"); bm.to_mesh(h.data); bm.free(); assert len(h.data.vertices) == len(keep)
    keys(h, None, [(a, D[keep]) for a, D in shapes.items()]); h["role"] = "body"
    for o in parts:
        for md in list(o.modifiers):
            if md.type != "ARMATURE": o.modifiers.remove(md)
        if o["role"] == "face":
            I, W = mapping(o["clo"], len(o.data.vertices))
            if len(I) == len(o.data.vertices): keys(o, None, [(a, (D[I]*W[..., None]).sum(1)) for a, D in shapes.items()])
    # --- hair that hangs free of the skull gets a bone of its own, so that it can swing
    hm = next((o for o in parts if o["role"] == "hair" and "hat" not in o.name), None); C0 = None
    if hm and g("hair", "short") in LOOSE:
        q = np.empty(len(hm.data.vertices)*3); hm.data.vertices.foreach_get("co", q); q = q.reshape(-1, 3); sk = eb[:13380]; sk = sk[sk[:, 2] > rig.data.bones["head"].head_local.z+.35*head]; mid = (sk.max(0)+sk.min(0))/2; rad = np.ptp(sk[:, 0])/2; far = np.linalg.norm((q-mid)/np.array((1, 1.18, 1.18)), axis=1)/rad; w = np.clip((far-1.12)/1.0, 0, 1); w = w*w*(3-2*w)*.95
        if w.max() > .15: C0 = (mid+np.array((0, rad*.75, 0)) if g("hair") == "ponytail" else mid, (q*w[:, None]**2).sum(0)/(w**2).sum())
    # --- eye bones
    ec = np.empty(len(eyes.data.vertices)*3); eyes.data.vertices.foreach_get("co", ec); ec = ec.reshape(-1, 3); cen = {}
    for sd, q in (("l", ec[:, 0] > 0), ("r", ec[:, 0] < 0)): b = ec[q]; cen[sd] = (b.max(0)+b.min(0))/2; cen[sd][1] = b[:, 1].max()-(b[:, 0].max()-b[:, 0].min())/2
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    for sd, c in cen.items(): b = rig.data.edit_bones.new("eye_"+sd); b.head = c; b.tail = c+np.array((0, -.03, 0)); b.parent = rig.data.edit_bones["head"]
    if C0: b = rig.data.edit_bones.new("hair"); b.head = C0[0]; b.tail = C0[1]; b.parent = rig.data.edit_bones["head"]
    bpy.ops.object.mode_set(mode="OBJECT"); eyes.vertex_groups.clear()
    if C0:
        for v in hm.data.vertices:
            for x in v.groups: x.weight *= 1-w[v.index]
        x = hm.vertex_groups.new(name="hair"); [x.add([i], float(k), "REPLACE") for i, k in enumerate(w) if k > .002]
    for sd in "lr": eyes.vertex_groups.new(name="eye_"+sd).add([i for i in range(len(ec)) if (ec[i, 0] > 0) == (sd == "l")], 1, "REPLACE")
    for vg in [v for v in h.vertex_groups if v.name not in rig.data.bones]: h.vertex_groups.remove(vg)
    # --- metadata used by the animation solver and the framing code
    sv = np.empty(len(shoes.data.vertices)*3); shoes.data.vertices.foreach_get("co", sv); sv = sv.reshape(-1, 3); hv = eb[:13380]
    rig["sole"] = float(sv[:, 2].min()); rig["foot_front"] = float(-sv[:, 1].min()); rig["foot_back"] = float(sv[:, 1].max()); rig["height"] = float(hv[:, 2].max()); rig["eye_z"] = float(cen["l"][2]); rig["eye_y"] = float(cen["l"][1])
    rig["butt"] = float(rig.data.bones["pelvis"].head_local.z-hv[(abs(hv[:, 0]) < .12*rig["height"]) & (hv[:, 1] > 0)][:, 2].min()) if False else .09*rig["height"]
    for md in h.modifiers: md.show_viewport = True
    if hm and g("hair", "short") not in ("none", "bald"):
        q = strands_color(hc, grey, hm); x = add_strands(hm, rec, rig, q, .35 if 40 <= age < 56 and not hc else 0)
        if x: parts.append(x)
    rig.name = "RIG"; h.name = "BODY"; bpy.context.view_layer.update()
    c = bpy.data.collections.new("CHAR"); bpy.context.scene.collection.children.link(c)
    for o in [rig, h, *parts]:
        for q in list(o.users_collection): q.objects.unlink(o)
        c.objects.link(o)
        if o is not rig and o.parent is not rig and o.get("role") != "strands": o.parent = rig
        for p in [p for p in o.keys() if p not in ("role", "sole", "foot_front", "foot_back", "height", "eye_z", "eye_y", "butt")]:
            try: del o[p]
            except Exception: pass
    bpy.ops.outliner.orphans_purge(do_recursive=True); kit.save(out); return out

if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--")+1:]; kit.TEX = int(a[1])
    for r in json.load(open(a[0], encoding="utf-8")): print("@@char", build(r), flush=True)
