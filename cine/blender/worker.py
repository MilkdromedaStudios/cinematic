"""Render worker. Runs inside Blender (`blender -b -P worker.py -- args`) or plain Python with the bpy module.
Claims frame chunks through atomic lock files, so any number of workers (or machines sharing the folder) cooperate."""
import hashlib, json, math, os, random, sys, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import bpy
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion
from bpy_extras.object_utils import world_to_camera_view
import kit, chars, envs, props, anim, body, fx, camera, shine
from kit import R, rgb, light, link, empty
from cine.config import CACHE
from cine.sets import SETS
ENV_REV = 16
def say(kind, **k): print("@@"+json.dumps(dict(k=kind, **k)), flush=True)

# ---------------------------------------------------------------- devices and engines
def device(want, only=None):
    """'auto' -> best GPU backend that has a device, else CPU. Returns (backend, device names)"""
    if want == "cpu": return "CPU", []
    try: pr = bpy.context.preferences.addons["cycles"].preferences
    except KeyError: return "CPU", []
    for b in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        if want not in ("auto", "gpu", b.lower()): continue
        try: pr.compute_device_type = b
        except TypeError: continue
        try: pr.refresh_devices()
        except Exception: pass
        d = [x for x in pr.devices if x.type == b]
        if d:
            if only is not None: d = d[only:only+1] or d
            for x in pr.devices: x.use = x in d
            for k, v in dict(use_hiprt=True, use_oneapirt=True, metalrt="AUTO").items():      # ray-tracing cores of AMD, Intel and Apple; OptiX always uses NVIDIA's
                try: setattr(pr, k, v)
                except (AttributeError, TypeError): pass
            return b, [x.name for x in d]
    try: pr.compute_device_type = "NONE"
    except TypeError: pass
    return "CPU", []

def setup(sc, S):
    r = sc.render; r.resolution_x, r.resolution_y = S["res"]; r.resolution_percentage = 100; r.use_persistent_data = True; r.threads_mode = "FIXED" if S.get("threads") else "AUTO"
    if S.get("threads"): r.threads = S["threads"]
    r.image_settings.file_format = S["fmt"]; r.image_settings.color_mode = "RGB"; r.image_settings.quality = 94
    if S["fmt"] == "PNG": r.image_settings.compression = 15
    r.use_motion_blur = S["blur"]; r.motion_blur_shutter = .45; r.film_transparent = False; r.use_high_quality_normals = False
    if S["engine"] == "eevee":
        r.engine = "BLENDER_EEVEE"; e = sc.eevee; e.taa_render_samples = S["spp"]
        for a, v in dict(use_raytracing=S["quality"] in ("medium", "rtx", "high", "ultra"), use_shadows=True, shadow_ray_count=1, shadow_step_count=4, use_volumetric_shadows=False, use_gtao=True).items(): hasattr(e, a) and setattr(e, a, v)
    else:
        r.engine = "CYCLES"; c = sc.cycles; c.device = "GPU" if S["backend"] != "CPU" else "CPU"; c.samples = S["spp"]; c.use_adaptive_sampling = S["spp"] >= 16; c.adaptive_threshold = .015 if S["quality"] in ("high", "ultra") else .03 if S["quality"] == "rtx" else .05; c.adaptive_min_samples = 0
        c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"; fine = S["quality"] in ("medium", "rtx", "high", "ultra")
        sc.cycles_curves.shape = "THICK" if S["quality"] == "ultra" else "RIBBONS"; sc.cycles_curves.subdivisions = 2
        for a, v in dict(denoising_use_gpu=S["backend"] != "CPU", denoising_prefilter="FAST" if S["quality"] in ("draft", "preview") else "ACCURATE", denoising_quality="FAST" if S["quality"] in ("draft", "preview") else "HIGH").items():
            try: setattr(c, a, v)
            except (AttributeError, TypeError): pass
        b = S["bounces"]; c.max_bounces = b; c.diffuse_bounces = min(b, 3); c.glossy_bounces = min(b, 5); c.transmission_bounces = min(b+1, 6); c.transparent_max_bounces = 12 if b > 2 else 8; c.volume_bounces = 0; c.caustics_reflective = c.caustics_refractive = False; c.sample_clamp_indirect = 3; c.blur_glossy = .3 if fine else .8; c.light_sampling_threshold = .02; c.seed = 1; c.use_animated_seed = False      # a new noise pattern per frame is what makes low-sample films boil
        for a, v in dict(use_fast_gi=b <= 3, fast_gi_method="REPLACE", ao_bounces_render=2, use_light_tree=True, tile_size=2048).items():
            try: setattr(c, a, v)
            except (AttributeError, TypeError): pass
        if c.use_fast_gi if hasattr(c, "use_fast_gi") else False: sc.world.light_settings.distance = 6
        c.debug_use_spatial_splits = False
    v = sc.view_settings; v.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try: v.look = lk; break
        except TypeError: pass

def luminance(sc, S, faces=()):
    """mean log luminance of a thumbnail of the current camera view, its highlights, and the lit side of the brightest face (centre, radius)"""
    r = sc.render; old = (r.resolution_x, r.resolution_y, r.filepath, r.image_settings.file_format, r.use_motion_blur, r.image_settings.color_mode); r.resolution_x, r.resolution_y = 96, 54; r.use_motion_blur = False; p = os.path.join(bpy.app.tempdir or str(CACHE), f"probe_{os.getpid()}.hdr"); r.image_settings.file_format = "HDR"; r.filepath = p; spp = sc.cycles.samples if r.engine == "CYCLES" else sc.eevee.taa_render_samples
    if r.engine == "CYCLES": sc.cycles.samples = 12
    try:
        bpy.ops.render.render(write_still=True); im = bpy.data.images.load(p, check_existing=False); im.colorspace_settings.name = "Non-Color"; a = np.empty(len(im.pixels), "f4"); im.pixels.foreach_get(a); a = a.reshape(-1, im.channels)[:, :3]; bpy.data.images.remove(im)
    finally:
        r.resolution_x, r.resolution_y, r.filepath, r.image_settings.file_format, r.use_motion_blur, r.image_settings.color_mode = old
        if r.engine == "CYCLES": sc.cycles.samples = spp
        os.path.exists(p) and os.remove(p)
    l = a@np.array([.2126, .7152, .0722]); P = l.reshape(54, 96); Y, X = np.mgrid[:54, :96]; F = 0
    for c, rad in faces:
        u, v, z = world_to_camera_view(sc, sc.camera, V(c)); w = world_to_camera_view(sc, sc.camera, V(c)+sc.camera.matrix_world.to_3x3()@V((rad, 0, 0))).x-u
        if z > .05: q = P[(X+.5-u*96)**2+(Y+.5-v*54)**2 < (w*96)**2]; F = max(F, float(np.percentile(q, 75))) if len(q) >= 6 else F
    l = np.sort(l); l = l[int(len(l)*.05):int(len(l)*.97)]; return float(np.exp(np.log(l+2e-4).mean())), float(l[int(len(l)*.90)]), F
def target(env, tod, kw):
    """brightness of the finished picture (mean log luminance): lit rooms stay readable at night, sunlit exteriors keep their colour"""
    if SETS[env]["inside"]: return .15 if tod in ("night", "moonrise", "dusk", "evening") and env not in ("workshop", "bedroom_m", "bedroom_t") and kw.get("lights") != "off" else TARGET.get(tod, .14)
    return TARGET.get(tod, .14)*(.78 if tod in ("day", "morning") else 1)
FACE = .36      # the sunlit side of a face keeps its colour instead of burning out
TARGET = dict(day=.15, morning=.14, evening=.10, dusk=.08, night=.055, dawn=.095, overcast=.13, moonrise=.06)

# ---------------------------------------------------------------- sets
def env_path(e): return os.fspath(CACHE/"envs"/f"{e['env']}_{hashlib.sha1(json.dumps([ENV_REV, e, kit.TEX, kit.DETAIL], sort_keys=True).encode()).hexdigest()[:12]}.blend")
def bake_env(e, S):
    p = env_path(e)
    if os.path.exists(p): return p
    sc = kit.fresh(); envs.build(e["env"], e["tod"], e.get("kw", {})); setup(sc, dict(S, engine="cycles", backend="CPU", blur=False)); m = SETS[e["env"]]; x0, y0, x1, y1 = m["bounds"]; cam = bpy.data.objects.new("probe", bpy.data.cameras.new("probe")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 24; lum = []
    for a, b in (((min(1.4, x1*.4), max(y0+.35, -7), 1.6), (-.2, min(y1, 4), 1.2)), ((max(-2.5, x0*.7), max(y0+.5, -4), 1.6), (1.5, min(y1, 3), 1.0))): cam.location = a; cam.rotation_euler = (V(b)-V(a)).to_track_quat("-Z", "Y").to_euler(); lum.append(luminance(sc, S))
    bpy.data.objects.remove(cam); t = envs.C.tod; sc["ev"] = max(-4, min(6.5, math.log2(target(e["env"], t, e.get("kw", {}))/max(1e-5, math.sqrt(lum[0][0]*lum[1][0]))))); sc["tod"] = t
    if e["env"] == "space": sc["ev"] = 0.0
    kit.save(p); return p

# ---------------------------------------------------------------- shot assembly
class World:
    def __init__(s): s.actors = {}; s.props = {}; s.marks = {}; s.ceil = 3; s.fx = None
    def point(s, n, t):
        if n in s.actors: return s.actors[n].head_pos(t)
        if n in s.props: return s.props[n].center(t)
        if n in s.marks: return V((*s.marks[n], 1.0))
        if isinstance(n, str) and "." in n:      # maya.hand, theo.chest
            a, b = n.split(".", 1)
            if a in s.actors: return s.actors[a].chest_pos(t)
        return None
    def height(s, n): return s.actors[n].H if n in s.actors else 1.6
    def size(s, n): return s.props[n].size if n in s.props else .5
    def shake(s, t): return s.fx.shake(t) if s.fx else 0

class Prop:
    def __init__(s, name, root, spec, world):
        s.name, s.root, s.spec, s.w = name, root, spec, world; root.rotation_mode = "QUATERNION"; lo, hi = kit.bounds(root); s.c = (lo+hi)/2; s.size = max(hi-lo); s.acts = sorted(spec.get("acts", []), key=lambda a: a["t0"]); s.sim = None; k = float(spec["start"].get("scale", 1)); s.k = k; s.size *= k; s.c *= k; s.spin = [o for o in root.children_recursive if o.get("spin") or o.get("ring") or o.get("wheel") or o.name.startswith("spin")]; s.lamps = [o for o in root.children_recursive if o.get("glowlight")]; s.cores = [m for o in root.children_recursive if o.type == "MESH" for m in o.data.materials if m and m.get("glow")]
    def state(s, t):
        """-> (pos, quat, mode, visible); mode is None or ('hand', actor, side, offset)"""
        st = s.spec["start"]; pos = V(st["pos"]); q = _quat(st.get("yaw", 0), st.get("tilt", 0), st.get("roll", 0)); mode = ("hand", st["hold"], st.get("side", "r"), st) if st.get("hold") else None; vis = not st.get("hidden"); prev = (pos, q, mode); blend = None
        for a in s.acts:
            if a["t0"] > t: break
            k = a["k"]
            if k == "move":
                e = anim.ss(a["t0"], a["t1"], t); p1 = V(a["to"]) if a.get("to") else pos; q1 = _quat(a.get("yaw", math.degrees(q.to_euler().z)), a.get("tilt", 0), a.get("roll", 0)); p0 = s._res(prev if mode else (pos, q, None), t) if mode else pos; arc = a.get("arc", 0); pos = p0.lerp(p1, e)+V((0, 0, arc*math.sin(math.pi*e))); q = q.slerp(q1, e); mode = None
            elif k == "hold": prev = (pos, q, mode); mode = ("hand", a["actor"], a.get("side", "r"), a); blend = (a["t0"], prev)
            elif k == "drop": 
                if s.sim is not None: x = (t-a["t0"])*48; i = min(len(s.sim)-1, max(0, int(x))); j = min(len(s.sim)-1, i+1); f = min(1, x-i); A, B = s.sim[i], s.sim[j]; qq = Quaternion(A[3:7]).slerp(Quaternion(B[3:7]), f); d = V(A[:3]).lerp(V(B[:3]), f); c = V(A[7:10]); pos = s.p_rel+d+(c-s.p_rel)-qq@(c-s.p_rel); q = qq@s.q_rel; mode = None
            elif k == "hide": vis = False
            elif k == "show": vis = True
        return pos, q, mode, vis, blend
    def _res(s, st, t): p = s.hand_m(st[2], t); return p.translation if p else st[0]
    def hand_m(s, mode, t):
        a = s.w.actors.get(mode[1])
        if not a: return None
        sd = mode[2]; o = mode[3]; 
        if sd == "both":
            A, B = a.hand_matrix("l"), a.hand_matrix("r"); m = Matrix.Translation((A.translation+B.translation)/2)@anim.rz(a.root(t)[1]).to_4x4(); return m@Matrix.Translation((0, -.02, -s.c.z*.9))
        m = a.hand_matrix(sd); f = o.get("fit", [0, 0, 0]); tl = o.get("tilt", 0); up = Matrix.Translation(m.translation)@anim.rz(a.root(t)[1]+R(o.get("yaw", 0))).to_4x4()@Matrix.Rotation(R(tl), 4, "X") if o.get("upright", True) else m
        return up@Matrix.Translation((f[0], f[1]-.0, f[2]-(s.c.z if s.size < .5 else s.c.z*1.2)*(1 if o.get("upright", True) else 0)))
    def center(s, t):
        p, q, m, v, b = s.state(t)
        if m: a = s.w.actors.get(m[1]); 
        if m and a:
            try: return s.hand_m(m, t)@s.c if a.hand else a.chest_pos(t)+anim.fwd(a.root(t)[1])*.34
            except KeyError: return a.chest_pos(t)
        return p+q@s.c
    def key(s, f, t, blur):
        p, q, m, vis, b = s.state(t)
        if m:
            M = s.hand_m(m, t)
            if M:
                p1, q1 = M.translation, M.to_quaternion()
                if b and t < b[0]+.25: e = anim.ss(b[0], b[0]+.25, t); p0, q0 = b[1][0], b[1][1]; p, q = p0.lerp(p1, e) if not b[1][2] else p1, q0.slerp(q1, e) if not b[1][2] else q1
                else: p, q = p1, q1
        r = s.root; r.location = p if vis else (0, 0, -950); r.scale = (s.k,)*3
        if blur and r.rotation_quaternion.dot(q) < 0: q = -q
        r.rotation_quaternion = q; sp = s.spec.get("spin", 1)
        for o in s.spin:
            if o.get("ring"): o.rotation_euler = (o.get("e0x", 0)+t*sp*.5*(-1)**o["ring"]*(.4+.2*o["ring"]), t*sp*.35*o["ring"], o["ring"]*.6+t*sp*.3) if s.spec.get("alive") or s.glow(t) > .4 else o.rotation_euler
            elif o.get("wheel"): d = (p-V(s.spec["start"]["pos"])).length; o.rotation_euler.y = d/o["wheel"]
            elif o.get("spin"): o.rotation_euler.y = t*o["spin"]*sp
            if blur: o.keyframe_insert("rotation_euler", frame=f)
        for o in r.children_recursive:
            if o.get("wiggle"): o.rotation_euler.z = o["wiggle"]*.25*(anim.nz(t, 3, 2.2)+(anim.nz(t, 4, 9)*3 if s.w.shake(t) or s.spec.get("quake") else 0)); blur and o.keyframe_insert("rotation_euler", frame=f)
            if o.get("lever"): o.rotation_euler.x = R(-28)+R(62)*max([anim.ss(a["t0"], a["t1"], t) for a in s.acts if a["k"] == "pull"] or [0]); blur and o.keyframe_insert("rotation_euler", frame=f)
        g = s.glow(t)
        for m_ in s.cores: i = kit.bsdf(m_).inputs["Emission Strength"]; i.default_value = g*5*s.w.gain**.6; blur and i.keyframe_insert("default_value", frame=f)
        for l in s.lamps: l.data.energy = g*l["glowlight"]*(1+.08*anim.nz(t, 6, 3))*3.2*s.w.gain**.8; blur and l.data.keyframe_insert("energy", frame=f)
        if blur: [r.keyframe_insert(x, frame=f) for x in ("location", "rotation_quaternion")]
    def glow(s, t):
        g = float(s.spec.get("kw", {}).get("glow", 0) or 0)
        for a in s.acts:
            if a["k"] == "glow" and t >= a["t0"]: g = anim.mix(g, a["v"], anim.ss(a["t0"], a["t1"], t))
        return g
def _quat(yaw, tilt=0, roll=0): return Quaternion((0, 0, 1), R(yaw))@Quaternion((1, 0, 0), R(tilt))@Quaternion((0, 1, 0), R(roll))

def append_char(rec, sub, coll=None):
    p = chars.path(rec); p = p if os.path.exists(p) else None
    if not p: raise RuntimeError("character is not baked: "+chars.key(rec))
    with bpy.data.libraries.load(p) as (a, d): d.collections = ["CHAR"]
    c = d.collections[0]; bpy.context.scene.collection.children.link(c); rig = next(o for o in c.objects if o.type == "ARMATURE")
    for o in c.objects:
        if o.type == "MESH" and sub and o.get("role") in ("body", "cloth"): m = o.modifiers.new("ss", "SUBSURF"); m.levels = 0; m.render_levels = sub if o["role"] == "body" else min(1, sub); m.use_limit_surface = False
        if o.type == "MESH" and o.get("role") == "shoes": pass
    rig.hide_render = True; return rig, c

FIXED = {"poster", "clock", "wallclock", "sign", "banner", "lamp", "chalkboard", "timeclock", "mirror", "ladder"}
class Shot:
    def __init__(s, J, S):
        s.J, s.S = J, S; kit.TEX, kit.DETAIL = S["tex"], S["detail"]; p = env_path(J["set"]); p = p if os.path.exists(p) else bake_env(J["set"], S)
        kit._mats.clear(); kit._models.clear(); fx._quad.clear(); bpy.ops.wm.open_mainfile(filepath=p); sc = s.sc = bpy.context.scene; setup(sc, S); sc.render.fps = max(1, round(J["fps"])); sc.render.fps_base = sc.render.fps/J["fps"]; m = SETS[J["set"]["env"]]; w = s.w = World(); w.ceil = m["h"]; w.marks = m["marks"]; s.blur = S["blur"]; ev0 = float(sc.get("ev", 0)); L = J.get("light", {}); w.gain = 2.0**(-ev0)
        if L.get("lights") == "off" or L.get("dim"):
            for o in list(sc.objects):
                if o.type == "LIGHT" and o.name.split(".")[0] in ("ceiling", "highbay", "pendant"): o.data.energy *= float(L.get("dim", 0.04))
        for n, a in J["actors"].items(): rig, c = append_char(a["rec"], S["subdiv"]); w.actors[n] = anim.Actor(n, rig, a, w)
        for a in w.actors.values(): a.sim.idle = body.plan(a, J["dur"], [b for b in w.actors.values() if b is not a], a.live*a.kid)
        for n, q in J.get("props", {}).items(): r = props.build(q["kind"], q.get("kw", {}), n); w.props[n] = Prop(n, r, q, w)
        s.extras(J.get("extras", []))
        w.fx = fx.FX(J.get("fx", []), w, sc, J["dur"], J["fps"]); s.physics(); 
        for a in w.actors.values(): a.key(1, J["dur"]*.4, True, False)
        for q in w.props.values(): q.key(1, J["dur"]*.4, False)
        bpy.context.view_layer.update(); s.cam = camera.Camera(J["cam"], w, sc, m["bounds"], m["inside"], J["dur"], S["res"][0]/S["res"][1]); s.cam.build(); s.cam.key(1, J["dur"]*.4, False); s.detail(); shine.apply(sc, J, S); s.expose(ev0, L); s.lamps(L); sc.cycles.use_light_tree = sum(o.type == "LIGHT" and o.data.energy > 0 for o in sc.objects) > 9; s.done = set(); s.last = None
    def detail(s):
        """match the number of hairs to the largest size each head reaches in the picture"""
        d = s.J["dur"]; h = s.S["res"][1]; ox = s.S["res"][0]/2/math.tan(s.cam.o.data.angle_x/2) if hasattr(s.cam.o.data, "angle_x") else h*2
        for a in s.w.actors.values(): px = max(.24*ox/max(.15, (s.cam.at(d*x)[0]-a.head_pos(d*x)).length) for x in (0, .25, .5, .75, 1)); shine.lod(a.rig, px); shine.thin(a.rig, px*(1 if a.name in s.cam.sub or not s.cam.sub else .5))
    def extras(s, X):
        T = {}; s.crowd = []
        for i, e in enumerate(X):
            k = json.dumps([e["rec"], e["pose"], e.get("arms")], sort_keys=True)
            if k not in T:
                rig, c = append_char(e["rec"], 0); a = anim.Actor("x%d" % i, rig, dict(start=dict(pos=[0, 0, 0], yaw=0, pose=e["pose"], seat=e.get("seat", .45), mood=e.get("mood", "neutral")), acts=[dict(k="arms", name=e["arms"], t0=-5)] if e.get("arms") else []), s.w); a.key(1, 1.0, True, False); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); g = bpy.data.collections.new("extra"); mw = rig.matrix_world.inverted()
                for o in c.objects:
                    if o.type == "MESH" and o.get("role") not in (None,): me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg); me.transform(o.matrix_world); q = bpy.data.objects.new("xm", me); g.objects.link(q)
                for o in list(c.objects): bpy.data.objects.remove(o)
                bpy.data.collections.remove(c); T[k] = g
            o = link(bpy.data.objects.new("extra", None)); o.instance_type = "COLLECTION"; o.instance_collection = T[k]; o.location = e["pos"]; o.rotation_euler.z = R(e["yaw"]); k_ = e.get("scale", 1); o.scale = (k_,)*3; s.crowd.append((o, k_, len(s.crowd)))
    def physics(s):
        J = s.J; D = [(n, a) for n, q in J.get("props", {}).items() for a in q.get("acts", []) if a["k"] == "drop"]
        if not D: return
        for a in s.w.actors.values(): a.solve(0)
        B = []; t0 = min(a["t0"] for _, a in D); sc = s.sc
        for n, a in D:
            p = s.w.props[n]
            for x in s.w.actors.values(): x.key(1, a["t0"], True, False)
            p.acts = [x for x in p.acts if x is not a]; p.key(1, a["t0"], False); p.acts = sorted(p.acts+[a], key=lambda x: x["t0"]); bpy.context.view_layer.update(); p.p_rel = p.root.location.copy(); p.q_rel = p.root.rotation_quaternion.copy(); B.append((n, p.root, a["t0"], a.get("vel", (0, 0, 0))))
        c = sum((b[1].location for b in B), V((0, 0, 0)))/len(B); near = []; loose = []; own_ = {n for n, _ in D}; own = {o for b in B for o in b[1].children_recursive}; skip = {o for q in s.w.actors.values() for o in q.rig.children}
        for o in sc.objects:
            if o.type != "MESH" or o in own or o in skip or o.get("veg") or o.hide_render or len(o.data.polygons) > 60000 or not o.data.polygons or o.name.startswith(("fx", "xm")): continue
            bb = [o.matrix_world@V(v) for v in o.bound_box]; lo = [min(p[i] for p in bb) for i in range(3)]; hi = [max(p[i] for p in bb) for i in range(3)]
            if all(lo[i]-2.2 < c[i] < hi[i]+2.2 for i in (0, 1)): near.append((sum(max(0, lo[i]-c[i], c[i]-hi[i]) for i in (0, 1)), len(near), o))
        # small things standing around are loose too: whatever is hit falls over
        boxes = [kit.bounds(b[1]) for b in B]
        for n, p in s.w.props.items():
            if n in own_ or p.acts or p.spec["start"].get("hold") or p.spec["start"].get("hidden") or p.size > .75 or p.spec["kind"] in FIXED or (p.root.matrix_world.translation-c).length > 2.6: continue
            p.key(1, t0, False); bpy.context.view_layer.update(); p.p_rel = p.root.location.copy(); p.q_rel = p.root.rotation_quaternion.copy(); lo, hi = kit.bounds(p.root)
            if any(all(lo[i] < h_[i]-.004 and hi[i] > l_[i]+.004 for i in range(3)) for l_, h_ in boxes): continue      # pushed into each other by the script: leave it alone
            boxes.append((lo, hi)); B.append((n, p.root, t0, None)); loose.append(n)
        fixed = {o for n in loose for o in s.w.props[n].root.children_recursive}; near = [x for x in near if x[2] not in fixed]; hold = {a.get("actor") for n, _ in D for a in [s.w.props[n].spec["start"], *s.w.props[n].spec.get("acts", [])]}|{s.w.props[n].spec["start"].get("hold") for n, _ in D}
        near.sort(key=lambda x: x[:2]); r = fx.simulate(sc, B, [x[2] for x in near[:70]], [(a, t0) for n, a in s.w.actors.items() if n not in hold and (a.head_pos(t0)-c).length < 7], J["dur"]-t0+.5, J["fps"], os.path.join(J["dir"], "physics.npz"))
        for n in r:
            if n in loose:
                if np.abs(r[n][:, :3]-r[n][0, :3]).max() < .015: continue      # never touched
                s.w.props[n].acts = [dict(k="drop", t0=t0)]
            s.w.props[n].sim = r[n]
        for n, p0 in [(n, r[n][:, :3]+r[n][:, 7:10]) for n in r if n not in loose]:      # whoever is hit feels it
            v = np.diff(p0, axis=0)*48
            for i in range(3, len(v)):
                dv = v[i]-v[i-1]; m = float(np.linalg.norm(dv[:2]))
                if m < 1.2: continue
                for q, a in s.w.actors.items():
                    t = t0+i/48; hd, ch = a.head_pos(t), a.chest_pos(t); c_ = V(p0[i])
                    if q not in hold and min((hd-c_).length, (ch-c_).length, (ch-V((0, 0, .35*a.H/1.7))-c_).length) < .42: a.sim.blows.append((t, -dv[:2]*min(1.2, .5*s.w.props[n].size/.2)*(.16 if (hd-c_).length < .22 else .10), (hd-c_).length < .22)); a.hits.append(dict(k="hit", name="flinch", t0=t, dur=.9, amt=min(1, .12*m))); a.hits.sort(key=lambda x: x["t0"])
        for a in s.w.actors.values():
            if a.sim.blows: b = a.sim.blows; a.sim = body.Body(a); a.sim.blows = b
    def expose(s, ev0, L):
        f = os.path.join(s.J["dir"], "exposure.json")
        if os.path.exists(f): ev = json.load(open(f))["ev"]
        else:
            s.sc.view_settings.exposure = 0; ev = ev0
            if s.J["set"]["env"] not in ("space",):
                t = s.J["dur"]*.4; on = [s.w.actors[n] for n in s.cam.sub if n in s.w.actors]
                for a in s.w.actors.values(): a.key(1, t, True, False)
                bpy.context.view_layer.update(); lo, hi, face = luminance(s.sc, s.S, [(a.head_pos(t), .055) for a in on]); m = math.log2(target(s.J["set"]["env"], s.sc.get("tod", "day"), s.J["set"].get("kw", {}))/max(1e-5, lo)); near = s.cam.kind in ("insert", "ecu"); ev = ev0+max(-2.6 if near else -1.6, min(1.6, (.8 if near else .5)*(m-ev0))); ev = max(ev0-3.5, min(ev, math.log2(1.3/max(1e-4, hi)), math.log2(FACE/max(1e-4, face))))      # keep highlights inside the picture
            json.dump(dict(ev=ev), open(f+str(os.getpid()), "w")); os.replace(f+str(os.getpid()), f)
        s.ev = ev+float(L.get("exposure", 0)); s.sc.view_settings.exposure = s.ev
    def lamps(s, L):
        """film-style key / fill / rim for the people in frame, scaled to the exposure so that every set lights the same way"""
        if not s.w.actors or L.get("key") == "0": return
        t = s.J["dur"]*.45; eye, tg, _, foc, _ = s.cam.at(t); on = [n for n in s.cam.sub if n in s.w.actors] or list(s.w.actors); P = [s.w.actors[n].head_pos(x) for n in on for x in (t, 0, s.J["dur"])]; c = sum(P, V((0, 0, 0)))/len(P); wd = max((p-c).length for p in P); v = eye-c; v.z = 0; v = v.normalized() if v.length > .01 else V((0, -1, 0)); tod = s.sc.get("tod", "day"); night = tod in ("night", "moonrise", "dusk"); g = 2.0**(-s.ev); d = 1.7+wd*1.1; d = min(d, 4.5)
        kc = rgb(L["color"]) if L.get("color") else kit.kelvin(dict(day=5600, morning=5300, evening=4000, night=4600, dusk=5200, dawn=3900, overcast=6200, moonrise=6500).get(tod, 5000)); rc = rgb(L["rimcolor"]) if L.get("rimcolor") else kit.kelvin(7800 if night else 6200); out = not SETS[s.J["set"]["env"]]["inside"]; want = (.085 if night else .055 if out and tod in ("day", "morning") else .105)*float(L.get("level", 1)); side = -1 if L.get("side") == "left" else 1; x0, y0, x1, y1 = SETS[s.J["set"]["env"]]["bounds"]; ins = SETS[s.J["set"]["env"]]["inside"]
        def lamp(ang, el, k, col, size, nm):
            if k <= 0: return
            q = anim.rz(R(ang))@v; loc = c+q*d*math.cos(R(el))+V((0, 0, d*math.sin(R(el))))
            if ins: loc = V((min(x1-.2, max(x0+.2, loc.x)), min(y1-.2, max(y0+.2, loc.y)), min(s.w.ceil-.12, loc.z)))
            dd = (loc-c).length; l = light("AREA", loc, want*k*g*math.pi**2*dd*dd/.4, col, size, c, name=nm); l.visible_camera = False; l.visible_glossy = nm != "fill"
            if s.S["engine"] == "eevee": l.data.use_shadow = nm == "key"
        lamp(42*side, 34, 1.25*float(L.get("key", 1)), kc, .9, "key"); lamp(-50*side, 12, .42*float(L.get("fill", 1)), kc, 1.8, "fill"); lamp(180-38*side, 38, 1.5*float(L.get("rim", 1)), rc, .6, "rim")
    def pose(s, idx):
        """put the scene at output frame idx (plus neighbours for motion blur)"""
        J = s.J; f = idx+1; need = [f-1, f, f+1] if s.blur else [f]
        for x in need:
            if s.blur and x in s.done: continue
            t = (x-1)/J["fps"]; first = s.last is None or not s.blur
            for a in s.w.actors.values(): a.key(x, t, first, s.blur)
            for p in s.w.props.values(): p.key(x, t, s.blur)
            for o, k_, i in s.crowd:      # background people: weight from foot to foot, breath, a slow turn
                z = o.get("yaw0", o.rotation_euler.z); o["yaw0"] = z; o.rotation_euler = (R(.9)*body.drift(t, 201+i*1.7), R(1.3)*body.drift(t, 301+i*1.7), z+R(5)*body.drift(t, 401+i*1.7)); o.scale.z = k_*(1+.0035*math.sin(t*1.7+i*2.1))
                if s.blur: o.keyframe_insert("rotation_euler", frame=x); o.keyframe_insert("scale", frame=x)
            s.cam.key(x, t, s.blur); s.w.fx.key(x, t, s.cam.o, s.blur); s.done.add(x); s.last = x
        s.sc.frame_set(f)
    def render(s, idx, out):
        s.pose(idx); r = s.sc.render; tmp = f"{out}.{os.getpid()}"+(".jpg" if s.S["fmt"] == "JPEG" else ".png"); r.filepath = tmp; r.use_file_extension = False; bpy.ops.render.render(write_still=True)
        if not os.path.exists(tmp) or os.path.getsize(tmp) < 100: raise RuntimeError("Blender wrote no image")
        os.replace(tmp, out)

# ---------------------------------------------------------------- job loop
def rss():
    try: import psutil; return psutil.Process().memory_info().rss/1e6
    except ImportError: return 0
def claim(p):
    try: fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd); return True
    except FileExistsError: return False
    except PermissionError: return False       # Windows: being deleted by the scheduler
def ext(S): return ".jpg" if S["fmt"] == "JPEG" else ".png"

def work(jobf, S):
    """render chunks until none is left; stays on one shot as long as possible (scene set-up is the expensive part)"""
    cur = None; bad = 0
    while True:
        Q = json.load(open(jobf, encoding="utf-8")); got = None
        held = {n[:-5] for n in os.listdir(Q["claims"]) if n.endswith(".lock")}; busy = {i.split("_")[0] for i in held}
        order = sorted((c for c in Q["chunks"] if c["id"] not in held), key=lambda c: (cur is None or c["shot"] != cur.J["id"], c["shot"] in busy, c["n"]))
        for c in order:      # own shot first, then untouched shots, then help others finish
            fr = [i for i in c["frames"] if not os.path.exists(os.path.join(c["dir"], "f%05d%s" % (i, ext(S))))]
            if fr and claim(os.path.join(Q["claims"], c["id"]+".lock")): got = c; break
        if not got: return 0
        try:
            if cur is None or cur.J["id"] != got["shot"]:
                if cur is not None and rss() > S.get("rss_limit", 1e9): os.remove(os.path.join(Q["claims"], got["id"]+".lock")); say("recycle", rss=round(rss())); return 75
                t = time.time(); J = json.load(open(os.path.join(got["dir"], "shot.json"), encoding="utf-8")); J["dir"] = got["dir"]; cur = None; cur = Shot(J, S); say("setup", shot=J["id"], s=round(time.time()-t, 2), rss=round(rss()))
            for i in fr: t = time.time(); cur.render(i*S["step"], os.path.join(got["dir"], "f%05d%s" % (i, ext(S)))); say("frame", shot=got["shot"], i=i, s=round(time.time()-t, 3), rss=round(rss()))
            say("chunk", id=got["id"]); bad = 0
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"; tb = traceback.format_exc(); gpu = S["engine"] == "cycles" and S["backend"] != "CPU"; say("error", shot=got["shot"], msg=msg[:600], tb=tb[-1800:], gpu=gpu); cur = None
            try: os.remove(os.path.join(Q["claims"], got["id"]+".lock"))
            except OSError: pass
            if gpu: S["backend"] = "CPU"; S["threads"] = 0; say("fallback", to="CPU", why=msg[:200]); continue       # out of VRAM or driver trouble: carry on with the processor
            bad += 1
            if bad > 1: return 3

def main():
    a = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]; mode, f = a[0], a[1] if len(a) > 1 else None
    if mode == "probe":
        b, n = device(a[1] if len(a) > 1 else "auto"); ee = None
        if "eevee" in a:
            try: sc = kit.fresh(); sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x = sc.render.resolution_y = 32; import gpu; gpu.init() if hasattr(gpu, "init") else None; ee = gpu.platform.renderer_get()
            except Exception as e: ee = f"unavailable: {e}"
        say("probe", backend=b, devices=n, blender=bpy.app.version_string, eevee=ee); return 0
    S = json.load(open(a[2], encoding="utf-8")); kit.TEX, kit.DETAIL = S["tex"], S["detail"]; S["backend"], n = device(S.get("device", "auto"), S.get("gpu")) if S["engine"] == "cycles" else ("GL", []); say("hello", pid=os.getpid(), backend=S["backend"], devices=n)
    if mode == "prep":     # bake characters and sets listed in f, sharing the list with other workers through claims
        P = json.load(open(f, encoding="utf-8"))
        for i, it in enumerate(P["items"]):
            if not claim(os.path.join(P["claims"], f"prep{i}.lock")): continue
            t = time.time()
            try: r = chars.build(it["rec"]) if it["k"] == "char" else bake_env(it["set"], S); say("prep", i=i, name=it["name"], s=round(time.time()-t, 1), path=r)
            except (Exception, SystemExit) as e: say("error", shot=it["name"], msg=f"{type(e).__name__}: {e}"[:600], tb=traceback.format_exc()[-1800:], gpu=False); return 3
        return 0
    if mode == "render": return work(f, S)
    raise SystemExit("unknown mode "+mode)

if __name__ == "__main__":
    try: rc = main()
    except SystemExit: raise
    except BaseException as e: say("error", shot="", msg=f"{type(e).__name__}: {e}"[:600], tb=traceback.format_exc()[-1800:], gpu=False); rc = 3
    sys.stdout.flush(); os._exit(rc or 0)
