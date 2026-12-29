"""Visual effects. Particles are closed-form functions of time (no caches, any frame at random); falling and thrown
props use Blender's rigid-body solver once per shot and replay the recorded motion."""
import math, os, random, time
import bpy
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion
from kit import *
from anim import ss, nz, mix
import kit

def soft(name, col, emit=0, dens=1.0):
    """camera-facing puff: radial falloff times noise. Far cheaper than volumetrics on every device"""
    k = "fx"+name; m = bpy.data.materials.get(k)
    if m: return m
    m = bpy.data.materials.new(k); t = nodes(m); N = t.nodes.new; L = t.links.new; b = bsdf(m); tc = N("ShaderNodeTexCoord"); oi = N("ShaderNodeObjectInfo"); mp = N("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-.5, -.5, 0); L(tc.outputs["UV"], mp.inputs[0]); ln = N("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L(mp.outputs[0], ln.inputs[0])
    n = N("ShaderNodeTexNoise"); n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = 3.2; n.inputs["Detail"].default_value = 4; w = N("ShaderNodeMath"); w.operation = "MULTIPLY"; w.inputs[1].default_value = 37; L(oi.outputs["Random"], w.inputs[0]); L(w.outputs[0], n.inputs["W"]); L(tc.outputs["UV"], n.inputs["Vector"])
    r = N("ShaderNodeMapRange"); r.interpolation_type = "SMOOTHSTEP"; r.inputs[1].default_value = .5; r.inputs[2].default_value = .05; L(ln.outputs["Value"], r.inputs[0]); a = N("ShaderNodeMath"); a.operation = "MULTIPLY"; L(r.outputs[0], a.inputs[0]); q = N("ShaderNodeMapRange"); q.inputs[1].default_value = .3; q.inputs[2].default_value = .72; L(n.outputs[0], q.inputs[0]); L(q.outputs[0], a.inputs[1])
    c = N("ShaderNodeSeparateColor"); L(oi.outputs["Color"], c.inputs[0]); x = N("ShaderNodeMath"); x.operation = "MULTIPLY"; L(a.outputs[0], x.inputs[0]); L(oi.outputs["Alpha"], x.inputs[1]); y = N("ShaderNodeMath"); y.operation = "MULTIPLY"; y.inputs[1].default_value = dens; y.use_clamp = True; L(x.outputs[0], y.inputs[0]); L(y.outputs[0], b.inputs["Alpha"]); b.inputs["Base Color"].default_value = (*rgb(col), 1); b.inputs["Roughness"].default_value = 1; b.inputs["Specular IOR Level"].default_value = 0
    if emit: b.inputs["Emission Color"].default_value = (*rgb(col), 1); b.inputs["Emission Strength"].default_value = emit
    return m
_quad = {}
def quad(m):
    q = _quad.get(m.name)
    try:
        if q: q.name; return q
    except ReferenceError: pass
    me = bpy.data.meshes.new("puff"); me.from_pydata([(-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0)], [], [(0, 1, 2, 3)]); u = me.uv_layers.new(name="UVMap")
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))): u.data[i].uv = c
    me.materials.append(m); _quad[m.name] = me; return me

class Swarm:
    """n objects driven by fn(i, t) -> None | (location, scale, rotation or 'cam', alpha)"""
    def __init__(s, me, n, fn): s.o = [link(bpy.data.objects.new("fx", me)) for _ in range(n)]; s.fn = fn; [setattr(o, "rotation_mode", "QUATERNION") or setattr(o, "visible_shadow", False) for o in s.o]
    def key(s, f, t, cam, blur):
        cq = cam.rotation_quaternion
        for i, o in enumerate(s.o):
            r = s.fn(i, t)
            if r is None: o.location = (0, 0, -900); o.scale = (0, 0, 0)
            else:
                p, k, q, a = r; o.location = p; o.scale = k if hasattr(k, "__len__") else (k, k, k); o.color = (1, 1, 1, a); o.rotation_quaternion = cq@Quaternion((0, 0, 1), i*1.7) if q == "cam" else q
            if blur: o.keyframe_insert("location", frame=f); o.keyframe_insert("scale", frame=f)
def _r(i, k, s=0): return random.Random(i*7919+k*104729+s*13).random()
def _tiny(m, r=.5): 
    n = "tiny"+m.name; me = bpy.data.meshes.get(n)
    if me: return me
    import bmesh; bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r); me = bpy.data.meshes.new(n); bm.to_mesh(me); bm.free(); me.materials.append(m); me.shade_smooth(); return me

class FX:
    def __init__(s, items, world, sc, dur, fps): s.w, s.sc, s.dur, s.fps = world, sc, dur, fps; s.sw = []; s.lights = []; s.shakes = []; [s.add(i) for i in items]
    def add(s, a):
        k = a["kind"]; t0 = a["t0"]; d = a.get("dur") or max(.1, s.dur-t0); kw = a.get("kw", {}); amt = float(kw.get("amount", 1)); at = a.get("at"); D = kit.DETAIL
        P = lambda t: V((0, 0, 1)) if at is None else (V(at) if isinstance(at, (list, tuple)) else (s.w.point(at, t) or V((0, 0, 1)))); col = kw.get("color"); env = lambda t: ss(t0, t0+.15, t)*(1-ss(t0+d-.3, t0+d, t))
        def lamp(power, c, r=.1, fl=0, off=(0, 0, .1)): l = light("POINT", (0, 0, 0), 0, c, r, name="fxlight"); s.lights.append((l, lambda t: (P(t)+V(off), power*env(t)*(1+fl*nz(t, 5, 7)))))
        def burst(n, me, life, vel, g=9.8, size=.01, drag=0, stretch=0, emitdur=None, fade=True, cont=True, spread=1, floor=None):
            e = emitdur if emitdur is not None else d; n = max(4, int(n*amt*D))
            def fn(i, t):
                L = life*(.6+.8*_r(i, 1)); 
                if cont and e > L: b = t0+(_r(i, 2)*L) ; c = math.floor((t-b)/L); b += c*L; i2 = i+int(c)*n
                    
                else: b = t0+_r(i, 2)*e; i2 = i
                x = t-b
                if x < 0 or x > L or b < t0-1e-6 or b > t0+e: return None
                a = 6.283*_r(i2, 3); u = _r(i2, 4); v = V((math.cos(a)*vel[0]*spread*(.3+u), math.sin(a)*vel[0]*spread*(.3+u), vel[1]*(.55+.75*_r(i2, 5)))); kx = (1-math.exp(-drag*x))/drag if drag else x; p = P(b)+v*kx-V((0, 0, g*x*x/2)); 
                if floor is not None and p.z < floor: p.z = floor+.003
                z = size*(.5+1.1*_r(i2, 6))*(1-(x/L)**2*.7 if fade else 1); vv = v*(math.exp(-drag*x) if drag else 1)-V((0, 0, g*x)); q = vv.to_track_quat("Z", "Y") if stretch else Quaternion((1, 0, 0), x*9+i); return p, (z, z, z*(1+stretch*vv.length)), q, 1
            s.sw.append(Swarm(me, n, fn))
        def puffs(n, m, life, rise, size, grow, spread=.1, alpha=.6, wind=(0.05, 0), emitdur=None):
            n = max(3, int(n*amt*D)); e = emitdur if emitdur is not None else d
            def fn(i, t):
                L = life*(.7+.6*_r(i, 1)); b = t0+_r(i, 2)*(L if e > L else e)
                if e > L: b += math.floor((t-b)/L)*L
                x = t-b
                if x < 0 or x > L or b < t0-1e-6 or b > t0+e: return None
                a = 6.283*_r(i, 3); h = x/L; r0 = spread*_r(i, 4)**.5; p = P(b)+V((math.cos(a)*r0*(1+h*1.6)+wind[0]*x+.10*size*nz(t, i, .5), math.sin(a)*r0*(1+h*1.6)+wind[1]*x, rise*x*(.7+.6*_r(i, 5)))); return p, size*(.6+.8*_r(i, 6))*(1+grow*h), "cam", alpha*ss(0, .18, h)*(1-ss(.45, 1, h))
            s.sw.append(Swarm(quad(m), n, fn))
        if k == "sparks": burst(90, _tiny(mat("spark", col or "#ffb050", emit=60)), .7, (1.6, 2.2), size=.006, stretch=.9); lamp(25*amt, col or "#ff9a40", .03, 1.2)
        elif k == "smoke": puffs(26, soft("smoke"+str(col), col or (.32, .31, .30), dens=1.3), 3.0, .55, .32, 2.2, .06)
        elif k == "steam": puffs(16, soft("steam", (.85, .85, .85), dens=.7), 1.6, .4, .10, 2.0, .03, .4)
        elif k == "dust": puffs(22, soft("dust", col or (.42, .34, .24)), 2.4, .18, .5, 1.6, .5, .45)
        elif k == "fog": puffs(30, soft("fog", col or (.62, .66, .72), dens=.9), 16, .02, 4.2, .5, 9, .42*amt, (.12, .02))
        elif k == "motes": 
            me = _tiny(mat("mote", (1, .9, .7), emit=1.5)); n = int(70*amt*D); s.sw.append(Swarm(me, n, lambda i, t: (P(0)+V(((_r(i, 1)-.5)*5+.3*nz(t, i, .12), (_r(i, 2)-.5)*4+.3*nz(t, i+50, .12), (_r(i, 3)-.5)*2.4+.3*nz(t, i+99, .1))), .0035*(.6+_r(i, 4)), Quaternion(), 1)))
        elif k == "fireflies": 
            me = _tiny(mat("firefly", (.65, 1, .25), emit=60)); s.sw.append(Swarm(me, int(34*amt), lambda i, t: (P(0)+V(((_r(i, 1)-.5)*13+1.2*nz(t, i, .2), _r(i, 2)*9-3+1.2*nz(t, i+50, .2), .3+_r(i, 3)*2+.5*nz(t, i+99, .2))), .018*max(0, math.sin(t*(1.2+_r(i, 4))+i))**2, Quaternion(), 1)))
        elif k in ("rain", "snow"):
            r = k == "rain"; me = _tiny(mat("rain", (.75, .82, .9), .2, emit=.5, alpha=.45) if r else mat("snow", (.95, .97, 1), .8)); sp = 8.5 if r else 1.0; n = int((900 if r else 420)*amt*D)
            def fn(i, t): z = 5-((_r(i, 3)*5+t*sp*(.85+.3*_r(i, 4))) % 5); return V(((_r(i, 1)-.5)*11+(0 if r else .3*nz(t, i, .4)), _r(i, 2)*11-5, z)), (.0045, .0045, .26) if r else .012*(.6+_r(i, 5)), Quaternion(), 1
            s.sw.append(Swarm(me, n, fn))
        elif k == "confetti":
            for j, c in enumerate(("crimson", "gold", "sky", "mint")): me = quad(mat("conf"+c, c, .6)); n = int(45*amt*D); s.sw.append(Swarm(me, n, lambda i, t, j=j: None if t < t0+_r(i, 9, j) else (P(0)+V(((_r(i, 1, j)-.5)*6+.3*nz(t, i, .7), (_r(i, 2, j)-.5)*4, 3.4-(t-t0-_r(i, 9, j))*(.7+.5*_r(i, 3, j)))), (.028, .05, 1), Quaternion((_r(i, 4, j), _r(i, 5, j), 1), t*(3+4*_r(i, 6, j))+i), 1)))
        elif k in ("fire", "embers"):
            if k == "fire": puffs(26, soft("flame", (1, .32, .04), 14, 1.5), .7, 1.0, .20*amt, .3, .08*amt, .9); puffs(12, soft("smoke", (.1, .1, .1)), 2.4, .8, .3, 1.8, .06, .4); lamp(70*amt, "#ff8a30", .12, .9, (0, 0, .25))
            burst(40, _tiny(mat("ember", "#ff7a20", emit=40)), 1.7, (.35, 1.0), g=-.2, size=.005)
        elif k in ("eruption", "erupt", "foam"):
            f = _tiny(mat("foam", col or (.80, .16, .05), .35, coat=.5, bump=.3, noise=.2)); burst(260, f, 1.1, (.75, 2.7), size=.030, fade=False, emitdur=min(d, float(kw.get("burst", 1.6))), cont=False); burst(170, f, .9, (.5, 1.0), size=.034, fade=False)
            h = float(kw.get("size", .45))
            def ooze(i, t):   # runs down the flanks
                x = (t-t0-_r(i, 1)*d*.6)/1.8
                if x < 0: return None
                a = 6.283*_r(i, 2); q = min(1, x*.8); rr = (.62*(q)**1.35+.08)*h/.6; return P(0)+V((rr*math.cos(a), rr*math.sin(a), -h*q-.01)), .035*(.6+_r(i, 3)), Quaternion(), 1
            s.sw.append(Swarm(f, int(230*amt*D), ooze)); puffs(16, soft("steam", (.85, .85, .85), dens=.7), 2.2, .7, .22, 2.4, .05, .4); s.shakes.append((t0, .7, .5*amt))
        elif k in ("explosion", "impact"):
            puffs(34, soft("boom", (1, .42, .08), 18, 1.6), .55, .9, .9*amt, 1.4, .3*amt, 1, emitdur=.12); puffs(34, soft("smoke", (.12, .11, .10), dens=1.5), 3.2, .8, .9*amt, 2.0, .45*amt, .8, emitdur=.35); burst(150, _tiny(mat("spark", "#ffb050", emit=60)), 1.4, (4, 5), size=.012, stretch=.5, emitdur=.08, cont=False); burst(60, _tiny(mat("debris", (.06, .05, .04), .9)), 1.8, (3, 5), size=.05, emitdur=.06, cont=False, fade=False, floor=0)
            l = light("POINT", (0, 0, 0), 0, "#ffa050", .4, name="fxlight"); s.lights.append((l, lambda t: (P(t)+V((0, 0, .8)), 5200*amt*ss(t0, t0+.05, t)*math.exp(-max(0, t-t0)*5)))); s.shakes.append((t0, 1.0, 1.6*amt))
        elif k == "meteor":
            a, b = V(kw.get("from_", (-14, 26, 17))), P(0) if at is not None else V((4, 24, 0)); pos = lambda t: a.lerp(b, min(1, max(0, (t-t0)/d))); hot = mat("mhot", (1, .5, .15), emit=60); s.sw.append(Swarm(_tiny(hot), 1, lambda i, t: (pos(t), .5, Quaternion(), 1) if t0 <= t < t0+d else None)); m = soft("trail", (1, .42, .10), 16, 1.6); m2 = soft("trail2", (.4, .32, .30), dens=.8)
            for mm, n, L, z, al in ((m, 46, .55, .75, 1), (m2, 40, 2.0, 1.0, .5)):
                def fn(i, t, L=L, z=z, al=al, n=n):
                    q = t-(i/n)*L
                    if q < t0 or q > t0+d: return None
                    h = i/n; return pos(q)+V((nz(q, i, 3), nz(q, i+9, 3), nz(q, i+5, 3)))*.35*h, z*(1-.7*h if al == 1 else .6+1.5*h), "cam", al*(1-h)
                s.sw.append(Swarm(quad(mm), n, fn))
            l = light("POINT", (0, 0, 0), 0, "#ff9a50", 1, name="fxlight"); s.lights.append((l, lambda t: (pos(t), 26000*amt if t0 <= t < t0+d else 0)))
        elif k == "glow": lamp(float(kw.get("power", 30))*amt, col or "#ffb35a", .08, float(kw.get("flicker", .15)))
        elif k in ("lightning", "flicker"):
            l = light("SUN" if k == "lightning" else "POINT", (0, 0, 9), 0, col or ("#cfe0ff" if k == "lightning" else "#fff0d0"), .05, name="fxlight"); s.lights.append((l, lambda t: (V((0, 0, 9)) if k == "lightning" else P(t), (9 if k == "lightning" else 60)*amt*(1 if t0 <= t <= t0+d and nz(math.floor(t*14), 3) > (.15 if k == "lightning" else -.1) else 0))))
        elif k == "shake": s.shakes.append((t0, d, float(kw.get("amount", 1))))
        elif k == "magic": burst(70, _tiny(mat("mg"+str(col), col or "#8fd0ff", emit=45)), 1.5, (.35, .5), g=-.25, size=.006); lamp(18*amt, col or "#8fd0ff", .08, .3)
        elif k == "godrays": m = soft("ray", (1, .9, .7), .5, .35); s.sw.append(Swarm(quad(m), 5, lambda i, t: (P(0)+V((-1.6+i*.8, .8, 1.6)), (.5, 4, 1), Quaternion((0, 1, 0), .45)@Quaternion((1, 0, 0), 1.57), .25*amt)))
        elif k in ("flash", "white", "whiteout", "black", "none"): pass   # handled in post
        else: raise ValueError(f"unknown fx '{k}'")
    def shake(s, t): return sum(a*math.exp(-3.2*(t-t0)/max(.05, d)) if t0 <= t <= t0+d*1.6 else 0 for t0, d, a in s.shakes)
    def key(s, f, t, cam, blur):
        for w in s.sw: w.key(f, t, cam, blur)
        for l, fn in s.lights:
            p, e = fn(t); l.location = p; l.data.energy = max(0, e)
            if blur: l.keyframe_insert("location", frame=f); l.data.keyframe_insert("energy", frame=f)

def simulate(sc, bodies, statics, people, dur, fps, cache):
    """rigid bodies. bodies: [(name, root, release time, velocity)] -> {name: [(loc, quat), ...] per frame at 48 Hz from release}"""
    if os.path.exists(cache): z = np.load(cache); return {k: z[k] for k in z.files}
    SIM = 48; RUN = 7; n = int(dur*SIM)+RUN; sc2 = sc; bpy.context.view_layer.update()
    old = (sc.frame_start, sc.frame_end, sc.render.fps); sc.render.fps = SIM; bpy.ops.rigidbody.world_add(); rw = sc.rigidbody_world; rw.collection = bpy.data.collections.new("rb"); rw.point_cache.frame_start = 1; rw.point_cache.frame_end = n; rw.substeps_per_frame = 12; act = []; tmp = []
    def body(o, typ, shape): rw.collection.objects.link(o); rb = o.rigid_body; rb.type = typ; rb.collision_shape = shape; rb.friction = .6; rb.restitution = .25; rb.use_margin = True; rb.collision_margin = .001; return rb
    for name, root, tr, vel in bodies:
        lo, hi = bounds(root); c = (lo+hi)/2; sz = hi-lo; pr = box("proxy", sz, c, mat("proxy"), bev=0); pr.hide_render = True; rb = body(pr, "ACTIVE", "BOX"); rb.mass = max(.05, sz.x*sz.y*sz.z*400); rb.angular_damping = .2
        if vel is None:      # at rest until something hits it
            pr.location = c; rb.use_deactivation = rb.use_start_deactivated = True; act.append((name, pr, c.copy(), root)); tmp.append(pr); continue
        v = V(vel)
        w = V((vel[1], -vel[0], .4))*.05; rb.kinematic = True      # a run-up as a guided body gives it its speed, then it is let go
        for f in range(1, RUN+1): pr.location = c-v*(RUN-f)/SIM; pr.rotation_euler = w*(f-RUN)/2; pr.keyframe_insert("location", frame=f); pr.keyframe_insert("rotation_euler", frame=f)
        rb.keyframe_insert("kinematic", frame=1); rb.kinematic = False; rb.keyframe_insert("kinematic", frame=RUN)
        for fc in kit_fcurves(pr): [setattr(k, "interpolation", "CONSTANT" if "kinematic" in fc.data_path else "LINEAR") for k in fc.keyframe_points]
        act.append((name, pr, c.copy(), root)); tmp.append(pr)
    for o in statics: body(o, "PASSIVE", "MESH")
    for a, t0 in people or ():      # bodies of the actors, moving as they move in the shot
        parts = (("pelvis", "neck_01", .125), ("neck_01", "head", .06), ("head", None, .105), ("lowerarm_l", "hand_l", .045), ("lowerarm_r", "hand_r", .045), ("thigh_l", "calf_l", .07), ("thigh_r", "calf_r", .07), ("calf_l", "foot_l", .055), ("calf_r", "foot_r", .055)); k = a.H/1.7; P = []
        for b0, b1, rad in parts:
            L = (a.h[b1]-a.h[b0]).length if b1 else .22*k; o = box("person", (rad*2*k, rad*(1.5 if b0 == "pelvis" else 2)*k, L), (0, 0, 0), mat("proxy"), bev=0); o.hide_render = True; o.rotation_mode = "QUATERNION"; rb = body(o, "PASSIVE", "BOX"); rb.kinematic = True; tmp.append(o); P.append((o, b0, b1, L))
        for f in range(1, n+1, 2):
            t = t0+(f-RUN)/SIM; pos, yaw, W = a.solve(t); M = Matrix.Translation(pos-V((0, 0, a.sole)))@Matrix.Rotation(yaw, 4, "Z")
            for o, b0, b1, L in P:
                X = M@W[b0]; p0 = X.translation; d = (M@W[b1]).translation-p0 if b1 else (X.to_3x3()@V((0, 1, 0))); d = d.normalized(); o.location = p0+d*L/2; o.rotation_quaternion = V((0, 0, 1)).rotation_difference(d); o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_quaternion", frame=f)
    out = {a[0]: [] for a in act}
    for f in range(1, n+1):
        sc.frame_set(f)
        for name, pr, c, root in act: m = pr.matrix_world.copy(); q = m.to_quaternion(); f >= RUN and out[name].append((*(m.translation-q@c.copy()*0-c), *q, *c))
    bpy.ops.rigidbody.world_remove()
    for o in tmp: bpy.data.objects.remove(o)
    sc.frame_start, sc.frame_end, sc.render.fps = old; res = {k: np.array(v, "f4") for k, v in out.items()}; tp = f"{cache}.{os.getpid()}.npz"; np.savez(tp, **res); os.replace(tp, cache); return res
def kit_fcurves(o):
    a = o.animation_data and o.animation_data.action
    if not a: return []
    if hasattr(a, "fcurves"): return list(a.fcurves)
    return [fc for l in a.layers for s in l.strips for cb in s.channelbags for fc in cb.fcurves]
