"""Body physics and idle life. The actions of the script say where people go; this layer gives them mass.
Every shot is simulated once from its start in fixed 60 Hz steps (well under a millisecond each), so any worker gets the same motion
for the same frame: balance and momentum of the trunk, soft knees, arms that hang and follow through, swinging hair, breath that
answers effort. On top come the small things a living person never stops doing: shifting weight, fidgeting, trembling, nodding along."""
import math, random
import numpy as np
from mathutils import Vector, Matrix, noise
R = math.radians; V = Vector; HZ = 60; T0 = -1.5; G = 9.81
def nz(t, s, f=1.0): return noise.noise(V((t*f, s*7.31, 3.17)))
def ss(a, b, x): x = min(1, max(0, (x-a)/(b-a))); return x*x*x*(x*(6*x-15)+10)
def drift(t, s): return nz(t, s, .17)+.45*nz(t, s+.37, .43)+.22*nz(t, s+.71, 1.05)
FEAR = dict(scared=1, cry=.8, pain=.8, nervous=.75, angry=.55, shout=.5, excited=.35, sad=.25, worried=.3)

class Spring:
    """damped oscillator around a target: frequency in Hz, damping ratio (below 1 it overshoots and settles)"""
    def __init__(s, n, f, z): s.x = np.zeros(n); s.v = np.zeros(n); s.w = 2*math.pi*f; s.z = z
    def step(s, force, target=0.0, lim=None):
        s.v += (-s.w*s.w*(s.x-target)-2*s.z*s.w*s.v+force)/HZ; s.x = s.x+s.v/HZ
        if lim is not None:
            m = float(np.linalg.norm(s.x))
            if m > lim: s.x *= lim/m; s.v *= .6
        return s.x

class State: pass
ZERO = State(); ZERO.v = np.zeros(28)
class Body:
    """state vector: 0-1 trunk lag (rad, world x y), 2-3 balance lean, 4 knees (m), 5 chest twist, 6-7 / 8-9 hanging arms, 10-12 / 13-15 gesture follow-through, 16-18 hair (rotation vector), 19 breath phase, 20 effort, 21-22 head lag"""
    def __init__(s, a):
        s.a = a; s.S = []; s.lag = Spring(2, 1.45, .36); s.knee = Spring(1, 2.3, .42); s.tw = Spring(1, 1.7, .42); s.arm = [Spring(2, .95, .20), Spring(2, 1.02, .20)]; s.ges = [Spring(3, 3.6, .58), Spring(3, 3.4, .58)]; s.hd = Spring(2, 2.6, .5); s.bal = np.zeros(2); s.acc = np.zeros(3); s.ya = 0.0; s.ph = a.seed*1.0; s.eff = 0.0; s.bob = s.bv = None; s.u = None; s.blows = []; s.prev = [s._drive(T0-2/HZ), s._drive(T0-1/HZ)]; s.fresh = True
    def _drive(s, t):
        p, y, g, u = s.a.root(t); b, _, _ = s.a.torso(t); return np.array((p.x, p.y, p.z+b["z"]+s.a.jump(t))), y, g, u, b
    def _step(s):
        a = s.a; t = T0+len(s.S)/HZ; P, y, g, u, b = s._drive(t); (P1, y1, *_), (P0, y0, *_) = s.prev[1], s.prev[0]; ac = (P-2*P1+P0)*HZ*HZ; m = float(np.linalg.norm(ac)); ac = ac*min(1, 16/max(m, 1e-6)); s.acc += (ac-s.acc)*.35; ya = max(-40, min(40, (y-2*y1+y0)*HZ*HZ)); s.ya += (ya-s.ya)*.3; s.prev = [s.prev[1], (P, y, g, u, b)]; up = 1-min(1, b.get("lie", 0)); run = bool(u is not None and g.get("run"))
        # footfalls push back through the legs
        kick = 0.0
        if u is not None:
            if s.u is not None and int(math.floor(u)) != s.u: kick = -(.55 if run else .16)
            s.u = int(math.floor(u))
        else: s.u = None
        for h in a.hits:
            if 0 <= t-h["t0"] < 1/HZ:
                n, am = h["name"], h.get("amt", 1); f = V((math.sin(y), -math.cos(y)))
                if n in ("shove", "flinch"): s.lag.v -= np.array(f)*(1.5 if n == "shove" else .7)*am; s.hd.v -= np.array(f)*1.0*am; kick -= .25*am
                elif n == "stumble": s.lag.v += np.array(f)*1.6*am; kick -= .4
        for bt, dv, hd in s.blows:
            if 0 <= t-bt < 1/HZ: (s.hd if hd else s.lag).v += dv*(2.2 if hd else 1.6); s.tw.v += .5*float(dv[0]); kick -= .2
        ah = s.acc[:2]; s.bal += (ah/G*.55-s.bal)*.12; s.lag.step(-ah*.95*up, lim=.34); s.hd.step(-ah*.55*up, lim=.22); s.knee.step(-s.acc[2]*.38, lim=.11); s.knee.v += kick*a.H/1.7; s.tw.step(-s.ya*.5*up, lim=.30)
        for q in s.arm: q.step(-ah*.62, lim=.30)
        load = 1 if run else .16 if u is not None else .1; s.eff += (load-s.eff)/HZ/(3.5 if load > s.eff else 9); s.ph += (1.45+2.9*s.eff)/HZ
        x = np.zeros(28); x[0:2] = s.lag.x; x[2:4] = s.bal; x[4] = s.knee.x[0]; x[5] = s.tw.x[0]; x[6:8] = s.arm[0].x; x[8:10] = s.arm[1].x; x[19] = s.ph; x[20] = s.eff; x[21:23] = s.hd.x
        if s.S: x[10:16] = s.S[-1][10:16]; x[16:19] = s.S[-1][16:19]
        st = State(); st.v = x; pos, yaw, W = a.solve(t, st)
        for i, sd in enumerate("lr"):      # gestures: the hand is thrown at its goal, not glued to it
            raw = np.array(a.raw[sd]); q = s.ges[i]
            if s.fresh: q.x = raw.copy()
            q.step(0, raw); x[10+3*i:13+3*i] = np.clip(q.x-raw, -.22, .22)
        if "hair" in a.rest: s._hair(x, pos, yaw, W)
        s.fresh = False; s.S.append(x)
    def _hair(s, x, pos, yaw, W):
        a = s.a; Rw = Matrix.Rotation(yaw, 3, "Z")@(W["head"]@a.rest["head"].inverted()).to_3x3(); d0 = a.b["hair"].tail_local-a.b["hair"].head_local; L = d0.length; anc = Matrix.Rotation(yaw, 3, "Z")@((W["head"]@a.rest["head"].inverted())@a.h["hair"]-V((0, 0, a.sole)))+pos; goal = anc+Rw@d0
        if s.bob is None: s.bob = goal.copy(); s.bv = V((0, 0, 0)); s.anc = anc.copy()
        va = (anc-s.anc)*HZ; s.anc = anc.copy(); w = 2*math.pi*1.15; down = V((0, 0, -1)); f = (goal-s.bob)*w*w-(s.bv-va*.25)*2*.16*w+(down-Rw@down)*G; s.bv += f/HZ; s.bob += s.bv/HZ; d = s.bob-anc; d = d.normalized()*L if d.length > 1e-5 else Rw@d0; l = Rw.transposed()@d
        if l.y < d0.y-.10*L: l.y = d0.y-.10*L; l = l.normalized()*L      # the neck is in the way
        q = d0.rotation_difference(l); ang = min(q.angle, .75); ax = q.axis if q.angle > 1e-5 else V((1, 0, 0)); l = Matrix.Rotation(ang, 3, ax)@d0; new = anc+Rw@l; s.bv += (new-s.bob)*HZ*.5 if (new-s.bob).length > .002 else V((0, 0, 0)); s.bob = new; x[16:19] = np.array(ax)*ang
    def at(s, t):
        f = max(0, (t-T0)*HZ); i = int(f)
        while len(s.S) < i+2: s._step()
        k = f-i; st = State(); st.v = s.S[i]*(1-k)+s.S[i+1]*k; return st

# ---------------------------------------------------------------- idle life
SLOT = 4.6
def _rand(*k): return random.Random(repr(k))
def stance(seed, t):
    """which leg carries the weight: -> (from, to, progress); -1 right leg, 1 left leg, 0 both"""
    i = math.floor(t/SLOT); v = lambda j: _rand(seed, "w", j).choice((-1, -.75, -.4, .3, .8, 1)) if j % 5 else 0.0
    st = (i+.15+.5*_rand(seed, "t", i).random())*SLOT; return v(i-1), v(i), ss(st, st+.95, t)
FIDGET = (("scratch", 1.5), ("clasp", 2.4), ("hips", 2.6), ("pockets", 2.8), ("fold", 2.4), ("behind", 2.6), ("support", 1.6))
def plan(a, dur, others, amt=1.0):
    """fills the empty moments of an actor: small gestures, sighs, glances and nods for whoever is speaking. Never touches scripted moves"""
    if amt <= 0 or dur < 1.2: return
    r = _rand(a.name, round(dur, 2), len(a.says), str(a.spec["start"].get("pos"))); talk = [(q["t0"]-.3, q["t0"]+q["dur"]+.2) for q in a.says]; busy = talk+[(m["t0"]-.5, m["t1"]+.6) for m in a.moves]+[(h["t0"]-.3, h["t0"]+h["dur"]+.2) for h in a.hits]; free = lambda t0, t1, B: all(t1 < b0 or t0 > b1 for b0, b1 in B); hits, arms, looks = [], [], []
    pose = {q["pose"][0] for q in a.segs}
    if pose <= {"stand"} and not any(m["k"] == "walk" for m in a.moves):
        span = [(q["t0"]-.4, q.get("t1", 1e9)+q.get("out", .5)) for q in a.arms]; t = r.uniform(.2, 2.2)
        while t < dur-.4:
            n, d = r.choice(FIDGET); d *= r.uniform(.8, 1.3)
            if r.random() < .42*amt and free(t, t+d+.6, busy+span): arms.append(dict(k="arms", name=n, t0=t, t1=t+d, side="both" if n in ("clasp", "fold", "behind") or n != "scratch" and r.random() < .4 else r.choice("lr"), **{"in": r.uniform(.5, .8), "out": .7})); t += d+1.5
            t += r.uniform(1.6, 4.2)
    for q in others:      # listening is an activity
        for sp in q.says:
            t = sp["t0"]+r.uniform(.7, 1.6)
            while t < min(dur, sp["t0"]+sp["dur"]+.3):
                if r.random() < .5*amt and free(t, t+.8, busy): hits.append(dict(k="hit", name=r.choice(("nod", "nod", "nod", "tilt")), t0=t, dur=r.uniform(.6, .95), n=r.choice((1, 1, 2)), amt=r.uniform(.22, .5)))
                t += r.uniform(1.4, 3.2)
    if dur > 3 and not others and r.random() < .5*amt:
        t = r.uniform(.6, dur-1.5)
        if free(t, t+1.6, busy): hits.append(dict(k="hit", name="sigh", t0=t, dur=1.8, amt=.7))
    a.arms = sorted(a.arms+arms, key=lambda q: q["t0"]); a.hits = sorted(a.hits+hits, key=lambda q: q["t0"])
