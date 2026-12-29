"""Automatic cinematography: turns 'cu maya', 'two maya theo', 'ots theo maya' ... into a camera path that respects
the 180-degree line, stays inside the set, avoids obstructions, keeps eyes on the upper third and holds focus."""
import math
import bpy
from mathutils import Vector as V, Matrix
from anim import ss, mix, nz, fwd, rz, yaw_of, wrap, R
SIZE = dict(ecu=.24, cu=.46, mcu=.66, ms=1.05, mls=1.5, full=2.15, wide=3.6, xwide=7.0)       # frame height in metres for a 1.7 m person
LENS = dict(ecu=90, cu=75, mcu=65, ms=50, mls=42, full=38, wide=30, xwide=24, two=45, ots=55, group=32, insert=70, pov=32, top=35)
NAMES = dict(closeup="cu", close="cu", medium="ms", mid="ms", master="wide", establish="xwide", twoshot="two", over="ots", detail="insert", long="full", cowboy="mls")

class Camera:
    def __init__(s, spec, world, sc, bounds, inside, dur, aspect):
        s.k, s.w, s.sc, s.b, s.inside, s.dur, s.asp = spec, world, sc, bounds, inside, max(dur, .1), aspect; s.kind = NAMES.get(spec["kind"], spec["kind"]); s.sub = spec.get("on", []); g = spec.get
        s.lens = float(g("lens") or LENS.get(s.kind, 45)); s.move = (g("move") or "").split("+"); s.amt = float(g("amount", 1)); s.fstop = float(g("f") or dict(ecu=2.0, cu=2.0, mcu=2.2, ms=2.8, ots=2.2, insert=2.8, two=3.2, mls=4).get(s.kind, 5.6)); s.off = 0.0; s.lift = 0.0; s.k_in = 1.0
        s.base = None; s.base = s._solve(); 
    def _pt(s, n, t): p = s.w.point(n, t); return p if p is not None else V((0, 0, 1))
    def _avg(s, n, t):
        a = s.w.actors.get(n)
        if not a: return s._pt(n, t)
        T = [t+d for d in (-.45, -.22, 0, .22, .45)]; T = [min(s.dur, max(0, x)) for x in T]; q = V((0, 0, 0)); 
        for x in T: q += s._pt(n, x)
        return q/len(T)
    def _face(s, n, t):
        a = s.w.actors.get(n)
        if not a: return 0.0
        y = a.root(t)[1]; g = a.gaze(max(t, .6), 0, .1)[0]; return y+max(-1.25, min(1.25, wrap(g-y)))*.92
    def _raw(s, t, off, lift):
        """-> eye, target, lens, focus point"""
        g = s.k.get; k = s.kind; sub = s.sub; f = math.tan(math.atan(18/s.lens))/s.asp; side = g("side"); fixed = g("follow") in ("0", "no")
        tt = s.dur*.5 if fixed else t
        if g("at"):
            eye = V(g("at")); tg = V(g("look")) if isinstance(g("look"), (list, tuple)) else s._avg(g("look") or (sub[0] if sub else ""), tt); return eye, tg, s.lens, tg
        if k == "ots" and len(sub) > 1:
            A, B = s._avg(sub[0], tt), s._avg(sub[1], tt); d = (B-A); d.z = 0; d = d.normalized() if d.length > .01 else V((0, -1, 0)); n = d.cross(V((0, 0, 1))); n = -n if n.y > 0 else n
            if side == "left": n = -n
            H = s.w.height(sub[1]); eye = B+d*(.62*H/1.5+.12)+n*.30+V((0, 0, .06*H+lift)); tg = A+n*.02+(B-A)*.0; tg.z = A.z-.03; q = tg-n*(-.10); return eye, q.lerp(A, .5), s.lens, A
        if k == "pov" and len(sub) > 0:
            A = s._avg(sub[0], tt); tg = s._avg(sub[1], tt) if len(sub) > 1 else A+fwd(s._face(sub[0], tt))*4; return A+(tg-A).normalized()*.18, tg, s.lens, tg
        if k == "two" or k == "group" or k in ("wide", "xwide") and len(sub) != 1 or len(sub) > 1:
            N = sub or list(s.w.actors) or [None]; P = []
            for n in N:
                for x in ((tt,) if k == "two" and not fixed else (0, s.dur*.33, s.dur*.66, s.dur)): P.append(s._pt(n, x) if n else V((0, .5, 1.0)))
            lo = V([min(p[i] for p in P) for i in range(3)]); hi = V([max(p[i] for p in P) for i in range(3)]); mid = (lo+hi)/2; ln = V((0, -1, 0))
            if k == "two" and len(N) > 1:
                d = s._pt(N[1], tt)-s._pt(N[0], tt); d.z = 0
                if d.length > .15: q = d.normalized().cross(V((0, 0, 1))); ln = -q if q.y > 0 else q
                ln = (ln+V((0, -.35, 0))).normalized()
            H = max([s.w.height(n) for n in N if n] or [1.6]); horiz = ln.cross(V((0, 0, 1))); wid = max(abs((p-mid).dot(horiz)) for p in P)*2; dep = max(abs((p-mid).dot(ln)) for p in P)
            fh = max({"two": .95*H/1.5, "group": 1.5, "wide": 2.7, "xwide": 6.5}.get(k, 1.3), (wid+(.75 if k == "two" else 1.15)*H/1.5)/s.asp)*float(g("size", 1)); a = R(float(g("angle", 0))+off+(0 if k == "two" else 14 if side != "left" else -14)); ln = rz(a)@ln; D = fh/2/f+dep*(.6 if len(N) < 4 else .85)
            top = hi.z+.16*H/1.5; tg = V((mid.x, mid.y, top-fh*(.40 if k == "two" else .46))); 
            if k in ("wide", "xwide", "group"): tg.z = max(tg.z, fh*.36 if s.inside else fh*.40)
            h = float(g("height") or (0 if k == "two" else .15)); eye = tg+ln*D; eye.z = (mid.z if k == "two" else max(1.25, mid.z))+h+lift; return eye, tg, s.lens, mid
        n = sub[0] if sub else (next(iter(s.w.actors), None)); 
        if n is None: return V((1.2, -5, 1.6)), V((0, 1, 1)), s.lens, V((0, 1, 1))
        if n not in s.w.actors:      # objects, marks and points
            p = s._avg(n, tt); z = s.w.size(n); fh = max(.09, z*float(g("size", 1))*2.3) if k in ("insert", "cu", "ecu") else max(.5, z*4) if k == "ms" else SIZE.get(k, 3); a = R(float(g("angle", 18))+off); el = R(float(g("tilt", 28)))+lift*.3; D = fh/2/f; d = rz(a)@V((0, -math.cos(el), math.sin(el))); eye = p+d*D; eye.z += float(g("height") or 0); return eye, p, s.lens, p
        e = s._avg(n, tt); H = s.w.height(n); fh = SIZE.get(k, 1.05)*H/1.7*float(g("size", 1))
        if k == "insert": fh = .5
        y = s._face(n, tt if not fixed else s.dur*.5); y = s._face(n, s.dur*.45) if not any(m["k"] in ("walk", "turn") for m in s.w.actors[n].moves) else y
        a0 = float(g("angle")) if g("angle") is not None else dict(cu=20, ecu=14, mcu=24, ms=28, mls=30, full=32, wide=34).get(k, 24); dirs = [rz(y+R(q))@V((0, -1, 0)) for q in (a0, -a0)]; order = sorted((0, 1), key=lambda i: dirs[i].y)
        i = order[0] if side is None else (1 if side == "left" else 0) if side in ("left", "right") else order[0]
        if side == "back": d = rz(y+math.pi+R(20))@V((0, -1, 0))
        elif side == "profile": q = [rz(y+R(z))@V((0, -1, 0)) for z in (85, -85)]; d = min(q, key=lambda v: v.y)
        else: d = dirs[i]
        d = rz(R(off))@d; D = fh/2/f; hgt = float(g("height") or 0); b, _, _ = s.w.actors[n].torso(tt)
        if k in ("full", "wide", "xwide"): p0 = s.w.actors[n].root(tt)[0]; tg = V((e.x, e.y, p0.z+(e.z-p0.z)*.56 if k == "full" else max(p0.z+.9, fh*.36)))
        else: tg = V((e.x, e.y, e.z-fh*dict(ecu=.02, cu=.05, mcu=.12, ms=.18, mls=.22).get(k, .15)))
        eye = tg+d*D; eye.z = mix(tg.z, e.z, .8)+hgt+lift
        if k == "top": eye = e+V((0, -.4, 3.2)); tg = e
        lead = rz(y)@V((0, -1, 0)); rt = d.cross(V((0, 0, 1))); tg = tg-rt*(-1)*0+rt*(lead.dot(rt))*fh*.13; return eye, tg, s.lens, e
    def _inside(s, eye, tg):
        if not s.inside or s.k.get("at"): return eye, 1.0
        x0, y0, x1, y1 = s.b; m = .22; d = eye-tg; k = 1.0
        for i, lo, hi in ((0, x0+m, x1-m), (1, y0+m, y1-m), (2, .15, s.w.ceil-.25)):
            if eye[i] < lo and d[i] < -1e-6: k = min(k, max(.12, (lo-tg[i])/d[i]))
            if eye[i] > hi and d[i] > 1e-6: k = min(k, max(.12, (hi-tg[i])/d[i]))
        return tg+d*k, k
    def _clear(s, eye, foc):
        """1.0 when the line of sight from the subject to the camera is free, else the free fraction"""
        dg = bpy.context.evaluated_depsgraph_get(); d = eye-foc; L = d.length; d.normalize(); st = min(.30, L*.4); o = foc+d*st; left = L-st; g = 0
        while left > .02 and g < 8:
            hit, p, n, i, ob, _ = s.sc.ray_cast(dg, o, d, distance=left)
            if not hit: return 1.0
            m = ob.active_material
            if ob.hide_render or m and m.name.startswith(("wglass", "fx")) or ob.get("veg"): st_ = (p-o).length+.02; o = o+d*st_; left -= st_; g += 1; continue
            return max(0, (p-foc).length/L)
        return 1.0
    def _solve(s):
        t = s.dur*.4; best = (-1, 0, 0)
        if s.k.get("at") or s.kind in ("pov",): return True
        for off, lift in ((0, 0), (12, 0), (-12, 0), (0, .35), (24, .1), (-24, .1), (38, .2), (-38, .2), (55, .3), (-55, .3), (0, .8), (80, .3), (-80, .3)):
            eye, tg, l, foc = s._raw(t, off, lift); eye, k = s._inside(eye, tg); c = min(s._clear(eye, foc+V((0, 0, -.02))), s._clear(eye, s._raw(s.dur*.9, off, lift)[3])); sc = c*(.55+.45*k)-abs(off)*.0022-lift*.06
            if sc > best[0]: best = (sc, off, lift, c)
            if c >= 1 and k > .8: break
        s.off, s.lift = best[1], best[2]; s.k_in = best[3] if len(best) > 3 and best[3] < 1 else 1.0; s._calm(); return True
    def _calm(s):
        """shorten a camera move that would pass behind or through something between it and the subject"""
        if not any(s.move) or s.k_in < 1: return
        A = s.amt; best = (-1, A)
        for q in (1, .6, .3, 0):
            s.amt = A*q; free = 1.0
            for x in (0, .25, .5, .75, 1):
                eye, tg, _, foc, _ = s.at(x*s.dur); w = (eye-tg).cross(V((0, 0, 1))).normalized()*(eye-tg).length*.11; free = min(free, *(s._clear(eye+w*k, foc) for k in (0, -1, 1)))
            if free > best[0]+.02: best = (free, s.amt)
            if free >= 1: break
        s.amt = best[1]
    def at(s, t):
        x = min(1, max(0, t/s.dur)); e = mix(x, ss(0, 1, x), .7); eye, tg, lens, foc = s._raw(t, s.off, s.lift); d = eye-tg; roll = 0; M = s.move; A = s.amt
        if "push" in M: d *= mix(1.0+.10*A, 1.0-.14*A, e)
        if "pull" in M: d *= mix(1.0-.14*A, 1.0+.22*A, e)
        if "orbit" in M: d = rz(R(mix(-13, 13, e)*A))@d
        if "orbitr" in M: d = rz(R(mix(13, -13, e)*A))@d
        rt = d.cross(V((0, 0, 1))).normalized(); D = d.length; up = V((0, 0, 1))
        if "track" in M: q = rt*mix(-.16, .16, e)*D*A; d += q; tg = tg+q*.8
        if "trackr" in M: q = rt*mix(.16, -.16, e)*D*A; d += q; tg = tg+q*.8
        if "crane" in M: d += up*mix(.34, .0, e)*D*A
        if "rise" in M: d += up*mix(.0, .34, e)*D*A
        if "tilt" in M: tg = tg+up*mix(-.22, .0, e)*D*A
        if "tiltup" in M: tg = tg+up*mix(.0, .25, e)*D*A
        if "pan" in M: tg = tg+rt*mix(.22, -.02, e)*D*A
        if "panr" in M: tg = tg+rt*mix(-.22, .02, e)*D*A
        if "zoom" in M: lens *= mix(1, 1.45, e)
        if "dolly" in M: z = mix(1, .62, e); d *= z; lens *= z
        if s.k_in < 1: d *= max(.2, s.k_in*.93); lens *= max(.35, s.k_in*.93)
        eye = tg+d; eye, k = s._inside(eye, tg); lens *= max(.42, k); hh = (.0025 if "locked" in M else .022 if "handheld" in M else .007)*min(3, max(.6, d.length)); f = .55
        eye = eye+V((nz(t, 201, f), nz(t, 202, f), nz(t, 203, f)))*hh; tg = tg+V((nz(t, 204, f), nz(t, 205, f), nz(t, 206, f)))*hh*.9
        sh = s.w.shake(t)
        if sh: q = V((nz(t, 211, 9), nz(t, 212, 9), nz(t, 213, 9)))*sh*.05*d.length**.5; eye += q; tg += q*2; roll += nz(t, 214, 8)*sh*2.4
        return eye, tg, max(12, lens), foc, roll+float(s.k.get("roll", 0))
    def build(s):
        c = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); s.sc.collection.objects.link(c); s.sc.camera = c; c.data.sensor_width = 36; c.data.clip_start = .03; c.data.clip_end = 600; c.data.dof.use_dof = s.k.get("dof") not in ("0", "off", "no"); c.data.dof.aperture_fstop = s.fstop; c.rotation_mode = "QUATERNION"; s.o = c; return c
    def key(s, f, t, blur):
        eye, tg, lens, foc, roll = s.at(t); c = s.o; c.location = eye; q = (tg-eye).to_track_quat("-Z", "Y")
        if roll: q = q@Matrix.Rotation(R(roll), 3, "Z").to_quaternion()
        c.rotation_quaternion = q; c.data.lens = lens; c.data.dof.focus_distance = max(.1, (foc-eye).dot((tg-eye).normalized()))
        if blur:
            for p in ("location", "rotation_quaternion"): c.keyframe_insert(p, frame=f)
            c.data.keyframe_insert("lens", frame=f); c.data.dof.keyframe_insert("focus_distance", frame=f)
