"""Procedural character animation. Every pose is a pure function of time, so any chunk of frames can be
rendered by any worker, in any order, and still match its neighbours exactly."""
import math, bisect
import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion, noise
R = math.radians; V = Vector
def ss(a, b, x):
    if b <= a: return 1.0 if x >= b else 0.0
    x = min(1, max(0, (x-a)/(b-a))); return x*x*x*(x*(6*x-15)+10)
def mix(a, b, t): return a+(b-a)*t
def nz(t, s, f=1.0): return noise.noise(V((t*f, s*7.31, 3.17)))
def rz(a): return Matrix.Rotation(a, 3, "Z")
def rx(a): return Matrix.Rotation(a, 3, "X")
def ry(a): return Matrix.Rotation(a, 3, "Y")
def wrap(a): return (a+math.pi) % (2*math.pi)-math.pi
def fwd(yaw): return V((math.sin(yaw), -math.cos(yaw), 0))
def yaw_of(d): return math.atan2(d[0], -d[1])
def basis(d, h):
    d = d.normalized(); h = h-d*h.dot(d); h = h.normalized() if h.length > 1e-6 else d.orthogonal().normalized(); return Matrix((d, h, d.cross(h))).transposed()

# hand poses: position / elbow / palm / fingers as (out, forward, up), in arm lengths from the shoulder
P = lambda pos, pole, palm, fing=None, curl=.25, yaw=False, clav=0: dict(pos=V(pos), pole=V(pole), palm=V(palm), fing=V(fing) if fing else None, curl=curl, yaw=yaw, clav=clav)
HANG = P((.15, .06, -.955), (.25, -1, 0), (-1, -.15, 0), None, .3, True)
ARMS = {
    "hang": HANG, "hips": P((.10, .06, -.66), (1, -.45, 0), (-.8, -.3, -.4), (-.35, .8, -.5), .35, True),
    "crossed": P((-.50, .34, -.40), (.55, .15, -1), (0, -1, 0), (-1, .1, .2), .3), "behind": P((-.10, -.24, -.74), (.7, -1, 0), (0, -1, 0), (-.5, 0, -1), .4),
    "clasp": P((-.24, .30, -.68), (.8, -.5, -.3), (-.6, -.7, 0), (-.7, .3, -.55), .5), "pockets": P((.07, .10, -.80), (.6, -1, 0), (-1, 0, 0), (-.15, .25, -1), .2, True),
    "think": P((-.24, .30, .08), (.35, .3, -1), (-.1, -1, .2), (-.25, -.1, 1), .6), "support": P((-.42, .28, -.50), (.6, 0, -1), (0, -1, 0), (-1, .1, .1), .4),
    "wave": P((.30, .24, .40), (.7, -.2, -1), (0, 1, 0), (0, .05, 1), .05), "raise": P((.05, .10, .96), (1, .3, 0), (0, 1, 0), (0, 0, 1), .05),
    "present": P((.32, .52, -.30), (.6, -.4, -1), (-.1, .2, 1), (.35, 1, .15), .15), "shrug": P((.36, .32, -.40), (.5, -.6, -1), (.1, .25, 1), (.8, .6, .2), .15, clav=14),
    "clap": P((-.25, .44, -.20), (.7, -.2, -1), (-1, 0, 0), (0, 1, .5), .08), "facepalm": P((-.24, .24, .30), (.5, .5, -1), (0, -1, 0), (-.55, -.1, .9), .15),
    "scratch": P((.02, -.02, .44), (1, .3, .1), (-.6, 0, -.6), (-.6, -.3, .5), .5), "hold": P((-.10, .46, -.40), (.7, -.6, -.6), (-1, 0, .25), (-.2, 1, .1), .45),
    "hold1": P((-.02, .42, -.36), (.5, -.5, -1), (-1, .1, .1), (0, 1, .25), .6), "work": P((-.12, .56, -.52), (.7, -.4, -.8), (-.5, 0, -1), (-.3, 1, -.35), .5),
    "talk": P((.14, .42, -.44), (.6, -.5, -1), (-.55, .15, .6), (.1, 1, .25), .25), "cheer": P((.25, .08, .93), (1, 0, 0), (0, 1, 0), (0, 0, 1), .9),
    "shield": P((-.12, .36, .32), (.7, .2, -1), (0, 1, .2), (-.2, .1, 1), .15), "gasp": P((-.27, .30, .12), (.6, .2, -1), (0, -1, 0), (-.7, 0, .7), .2),
    "hug": P((-.20, .70, -.06), (1, .1, -.3), (-.2, -1, 0), (-.85, .5, 0), .2), "push": P((-.02, .93, -.04), (.8, 0, -.6), (0, 1, 0), (0, .25, 1), .05), "fist": P((-.02, .62, -.12), (.6, -.3, -1), (-.1, 0, -1), (0, 1, .05), 1),
    "highfive": P((.0, .62, .42), (.6, 0, -1), (0, 1, 0), (0, .1, 1), .02), "phone": P((-.10, .10, .20), (.7, .3, -1), (-1, 0, 0), (-.2, .1, 1), .55), "heart": P((-.30, .26, -.16), (.8, .1, -1), (0, -1, 0), (-1, 0, .3), .1),
    "desk": P((-.28, .52, -.46), (.9, -.1, -.6), (0, 0, -1), (-.9, .4, 0), .25), "knees": P((-.06, .62, -.62), (.6, -.4, -.6), (0, -.1, -1), (-.1, 1, -.4), .3), "lap": P((-.16, .40, -.70), (.7, -.5, -.5), (-.1, 0, -1), (-.5, 1, -.2), .3),
    "side": P((.10, .02, -.96), (.3, -1, 0), (-1, 0, 0), None, .3), "fold": P((-.28, .28, -.45), (.6, -.3, -1), (0, -1, 0), (-1, .2, .1), .3), "point": P((0, .97, 0), (.4, -.3, -1), (-.3, 0, -1), (0, 1, 0), 1),
}
TWO = {"hips", "crossed", "behind", "clasp", "pockets", "present", "shrug", "clap", "hold", "work", "cheer", "shield", "hug", "push", "desk", "knees", "lap", "hang", "fold", "talk"}

# expressions as face-unit weights
def _lr(**k): return {f"{n}{s}": v for n, v in k.items() for s in ("Left", "Right")}
MOODS = {
    "neutral": dict(_lr(mouthSmile=.10, browOuterUp=.10, browDown=.14)), "happy": dict(_lr(mouthSmile=.62, cheekSquint=.4, eyeSquint=.18, browOuterUp=.12)), "smile": dict(_lr(mouthSmile=.42, cheekSquint=.2)), "laugh": dict(_lr(mouthSmile=.85, cheekSquint=.75, eyeSquint=.45), jawOpen=.28),
    "excited": dict(_lr(mouthSmile=.65, browOuterUp=.6, eyeWide=.4), browInnerUp=.4, jawOpen=.1), "sad": dict(_lr(mouthFrown=.55, eyeSquint=.12), browInnerUp=.85, mouthShrugLower=.25), "cry": dict(_lr(mouthFrown=.8, eyeSquint=.5, mouthStretch=.35), browInnerUp=1, mouthShrugLower=.4),
    "angry": dict(_lr(browDown=.85, eyeSquint=.3, noseSneer=.35, mouthPress=.35, mouthFrown=.25)), "annoyed": dict(_lr(browDown=.45, eyeSquint=.35, mouthPress=.4), mouthLeft=.12), "surprised": dict(_lr(browOuterUp=.85, eyeWide=.8), browInnerUp=.8, jawOpen=.3),
    "scared": dict(_lr(eyeWide=.85, mouthStretch=.45, browOuterUp=.25), browInnerUp=.95, jawOpen=.14), "worried": dict(_lr(mouthFrown=.25, mouthPress=.2, browDown=.15), browInnerUp=.75), "smug": dict(mouthSmileLeft=.6, cheekSquintLeft=.3, browOuterUpRight=.55, eyeSquintLeft=.3, eyeSquintRight=.2),
    "disgust": dict(_lr(noseSneer=.75, mouthUpperUp=.3, browDown=.4, eyeSquint=.35)), "tired": dict(_lr(eyeBlink=.34, mouthFrown=.15), browInnerUp=.25), "think": dict(_lr(eyeSquint=.25), browDownLeft=.35, browOuterUpRight=.4, mouthPucker=.18, mouthRight=.2),
    "confused": dict(browDownLeft=.55, browOuterUpRight=.6, mouthFrownLeft=.3, eyeSquintLeft=.3, browInnerUp=.2), "determined": dict(_lr(browDown=.55, eyeSquint=.22, mouthPress=.4)), "proud": dict(_lr(mouthSmile=.4, browOuterUp=.2, eyeSquint=.15), jawForward=.15), "tender": dict(_lr(mouthSmile=.28, eyeSquint=.12), browInnerUp=.45),
    "embarrassed": dict(_lr(mouthPress=.4, mouthSmile=.2, eyeSquint=.15), browInnerUp=.55), "shy": dict(_lr(mouthSmile=.25, mouthPress=.2), browInnerUp=.4), "sleep": dict(_lr(eyeBlink=1)), "closed": dict(_lr(eyeBlink=1)), "awe": dict(_lr(browOuterUp=.55, eyeWide=.5), browInnerUp=.55, jawOpen=.2), "deadpan": dict(_lr(eyeBlink=.12, mouthPress=.15)),
}
MOODS.update(shout=MOODS["angry"], whisper=MOODS["worried"], quiet=MOODS["tender"], dry=MOODS["deadpan"], nervous=MOODS["worried"], hopeful=MOODS["tender"], amused=MOODS["smile"], focus=MOODS["determined"], sarcastic=MOODS["smug"], pain=MOODS["cry"], relieved=MOODS["smile"], fast=MOODS["neutral"], slow=MOODS["neutral"])
import lips, body
MOUTH = ("mouth", "jaw")
UPPER = {"happy", "laugh", "excited", "cheer"}

class Actor:
    def __init__(s, name, rig, spec, world):
        s.lips = {}
        s.name, s.rig, s.spec, s.world = name, rig, spec, world; s.b = rig.data.bones; s.rest = {b.name: b.matrix_local.copy() for b in s.b}; s.h = {n: s.b[n].head_local.copy() for n in s.rest}
        s.par = {b.name: b.parent.name if b.parent else None for b in s.b}; s.order = [n for n in s.b.keys() if not s.par[n]]
        for n in s.order: s.order += [c.name for c in s.b[n].children]
        for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
        s.sole = rig["sole"]; s.H = rig["height"]; h = s.h; s.leg = (h["calf_l"]-h["thigh_l"]).length+(h["foot_l"]-h["calf_l"]).length; s.arm = (h["lowerarm_l"]-h["upperarm_l"]).length+(h["hand_l"]-h["lowerarm_l"]).length
        s.ank = h["foot_l"].z-s.sole; s.hw = abs(h["foot_l"].x)*.62; s.pz = h["pelvis"].z-s.sole; s.fb = max(.06, (rig["foot_front"]+h["foot_l"].y)*.62); s.fh = max(.03, (rig["foot_back"]-h["foot_l"].y)*.75)
        mp = h["ball_l"]-h["foot_l"]; s.splay = math.atan2(mp.x, -mp.y); s.eye = rig["eye_z"]-s.sole; s.seed = sum(map(ord, name)) % 97; s.fing = {}
        for sd in "lr":
            f = (h["middle_01_"+sd]-h["hand_"+sd]).normalized(); q = h["index_01_"+sd]-h["pinky_01_"+sd]; n = f.cross(q).normalized()*(1 if sd == "l" else -1); s.fing[sd] = (f, n, basis(f, n))
        s.meshes = [o for o in rig.children if o.type == "MESH" and o.data.shape_keys]; s.units = sorted({k.name for o in s.meshes for k in o.data.shape_keys.key_blocks}-{"Basis"})
        A = spec["acts"]; g = lambda *k: sorted([a for a in A if a["k"] in k], key=lambda a: a["t0"])
        s.moves = g("walk", "turn", "pose"); s.looks = g("look"); s.arms = g("arms"); s.moods = g("mood"); s.says = g("say"); s.hits = g("hit"); s.hand = {}; s.raw = {}; s._segs(); s.live = float(spec["start"].get("idle", 1)); s.kid = 1.3 if s.H < 1.5 else 1; s.sim = body.Body(s)

    # ---------------- root motion
    def _segs(s):
        st = s.spec["start"]; pos = V(st["pos"]); yaw = R(st.get("yaw", 0)); pose = (st.get("pose", "stand"), st.get("seat", .45)); s.segs = [dict(k="hold", t0=-1e9, t1=-1e9, pos=pos, yaw=yaw, pose=pose)]
        for a in s.moves:
            t0 = max(a["t0"], s.segs[-1]["t1"]) if a["k"] != "walk" or a.get("ease", (1, 1))[0] else a["t0"]; t1 = max(a["t1"], t0+.05); g = dict(k=a["k"], t0=t0, t1=t1, pos0=pos, yaw0=yaw, pose0=pose)
            if a["k"] == "walk":
                pts = [V(p) for p in a["pts"]]; g["style"] = a.get("style", "walk"); es, ee = a.get("ease", (1, 1)); C = _smooth(pts); L = [0]
                for p, q in zip(C, C[1:]): L.append(L[-1]+(q-p).length)
                D = L[-1]; run = g["style"] in ("run", "sprint"); sl = s.H*dict(run=.62, sprint=.8, sneak=.30, slow=.33, march=.44).get(g["style"], .41); e = .5*es+.5*ee; N = max(1+es*ee, round(D/sl+e)); g.update(C=C, L=L, D=D, N=N, v=D/max(.5, N-e), es=es, ee=ee, run=run)
                pos = C[-1]; yaw = yaw_of(C[-1]-C[-2]); pose = ("stand", .45)
            elif a["k"] == "turn": yaw = yaw+wrap(R(a["yaw"])-yaw)
            else:
                pose = (a["name"], a.get("seat", .45))
                if a.get("pos"): pos = V(a["pos"])
                if a.get("yaw") is not None: yaw = yaw+wrap(R(a["yaw"])-yaw)
            g.update(pos=pos, yaw=yaw, pose=pose); s.segs.append(g)
    def _at(s, t):
        g = s.segs[0]
        for q in s.segs:
            if q["t0"] <= t: g = q
        return g
    def _path(s, g, d):
        C, L = g["C"], g["L"]
        if d <= 0: u = (C[1]-C[0]).normalized(); return C[0]+u*d, yaw_of(u)
        if d >= L[-1]: u = (C[-1]-C[-2]).normalized(); return C[-1]+u*(d-L[-1]), yaw_of(u)
        i = min(len(L)-2, bisect.bisect_right(L, d)-1); k = (d-L[i])/max(1e-9, L[i+1]-L[i]); u0 = C[i+1]-C[i]; u1 = C[min(i+2, len(C)-1)]-C[min(i+1, len(C)-2)]; return C[i].lerp(C[i+1], k), yaw_of(u0.lerp(u1, k))
    def _phase(s, g, t): return g["N"]*(t-g["t0"])/(g["t1"]-g["t0"])
    def _dist(s, g, u):
        v, N = g["v"], g["N"]
        if g["ee"] and u > N-1 and N > 1: x = N-u; return g["D"]-v*(max(0, x)**2/2)
        if g["es"]: return v*u*u/2 if u < 1 else v*(u-.5)
        return v*u
    def root(s, t):
        """-> world position (ground), yaw, segment, travel phase"""
        g = s._at(t)
        if g["k"] == "hold" or t >= g["t1"] and not (g["k"] == "walk" and not g["ee"]): return g["pos"], g["yaw"], g, None
        if g["k"] == "walk":
            u = s._phase(g, t); p, y = s._path(g, s._dist(g, u)); y0 = g["yaw0"]
            if g["es"]: y = y0+wrap(y-y0)*ss(0, .9, u)
            return p, y, g, u
        k = ss(g["t0"], g["t1"], t); return g["pos0"].lerp(g["pos"], k), mix(g["yaw0"], g["yaw"], k), g, None
    def stance(s, pos, yaw, sd):
        x = s.hw if sd == "l" else -s.hw; o = .025*s.H*((s.seed % 5)-2)/2*(1 if sd == "l" else -1); return pos+rz(yaw)@V((x, o, 0)), yaw+R((9 if sd == "l" else -9))
    def _plant(s, g, j, sd):
        """world position + yaw of the foot that lands at the end of step j"""
        if j < 0 and g["es"]: return s.stance(g["pos0"], g["yaw0"], sd)
        d = s._dist(g, min(j+1, g["N"]) if g["ee"] else j+1)+g["v"]*(.24 if g["run"] else .5)
        if g["ee"] and j >= g["N"]-2: return s.stance(g["pos"], g["yaw"], sd)
        if g["ee"]: d = min(d, g["D"])
        p, y = s._path(g, d); x = (s.hw if sd == "l" else -s.hw)*(.45 if g["run"] else .8); return p+rz(y)@V((x, 0, 0)), y+R(5 if sd == "l" else -5)
    def feet(s, t):
        """{side: (world anchor, yaw, pitch, lift)}"""
        pos, yaw, g, u = s.root(t); out = {}
        for sd in "lr":
            if u is None:
                if g["k"] == "turn" and t < g["t1"] or g["k"] == "pose" and t < g["t1"] and (g["pos"]-g["pos0"]).length > .02:   # step around on the spot
                    a, ya = s.stance(g["pos0"], g["yaw0"], sd); b, yb = s.stance(g["pos"], g["yaw"], sd); first = (g["yaw"] > g["yaw0"]) == (sd == "l"); x = (t-g["t0"])/(g["t1"]-g["t0"]); w = ss(0 if first else .45, .55 if first else 1, x); amt = min(1, (abs(yb-ya)/.5+(b-a).length/.2)); out[sd] = (a.lerp(b, w), mix(ya, yb, w), 14*math.sin(math.pi*w)*amt, .05*math.sin(math.pi*w)*amt)
                else: p, y = s.stance(g["pos"], g["yaw"], sd) if t >= g["t1"] else s.stance(pos, yaw, sd); out[sd] = (p, y, 0, 0)
                continue
            par = 0 if sd == ("l" if s.seed % 2 else "r") else 1; sa, sb = (-.42, 0) if g["run"] else (.06, .06); j = int(math.floor(u))-1; j += (j-par) % 2
            while u > j+1-sb: j += 2
            a, ya = s._plant(g, j-2, sd); b, yb = s._plant(g, j, sd); w = min(1, max(0, (u-j-sa)/(1-sb-sa)))
            if g["ee"] and j >= g["N"]: a, ya = b, yb = s.stance(g["pos"], g["yaw"], sd); w = 1
            e = w*w*(3-2*w); p = a.lerp(b, e); f = fwd(yaw); rel = (pos-p).dot(f)/s.leg; H = dict(sneak=.13, march=.2, run=.20, sprint=.27).get(g["style"], .075)*s.leg*min(1, (b-a).length/(.3*s.leg)); lift = H*math.sin(math.pi*min(1, w**.85))
            pit = 48*ss(.10, .58, rel)-16*ss(.10, .5, -rel)*(0 if g["run"] else 1)+(30 if not g["run"] else 38)*math.sin(math.pi*min(1, w*1.5))*(1-w)*(1 if w > 0 else 0)
            if g["run"] and 0 < w < 1: lift += .28*s.leg*math.sin(math.pi*min(1, w*1.25))**2*(1 if w < .8 else 0)
            out[sd] = (p, mix(ya, ya+wrap(yb-ya), e), pit, max(0, lift))
        return pos, yaw, g, u, out

    # ---------------- body poses (pelvis height/forward offset, tilts, feet) in metres and degrees
    def base(s, pose):
        n, seat = pose; L = s.leg; hw = s.hw; st = dict(z=s.pz-.018*L, y=0, pit=0, sp=0, roll=0, feet=None, kn=0)
        if n in ("sit", "slouch"): st.update(z=seat+.052*s.H, pit=-6 if n == "sit" else -16, sp=8 if n == "sit" else 20, feet=[(hw*1.15, .44*L+.02, 0, 7, 0), (-hw*1.15, .40*L, 0, -7, 0)]); 
        elif n == "floor": st.update(z=.075*s.H, pit=-10, sp=22, feet=[(-hw*.9, .30*L, 0, 70, 0), (hw*.9, .40*L, 0, -70, 0)], kn=1.1)
        elif n == "hugknees": st.update(z=.075*s.H, pit=-12, sp=26, feet=[(hw, .52*L, 0, 4, 0), (-hw, .50*L, 0, -4, 0)])
        elif n == "kneel": st.update(z=.60*L+s.ank, pit=2, sp=6, feet=[(hw*1.1, .36*L, 0, 4, 0), (-hw*1.0, -.42*L, .0, -4, 55)])
        elif n == "kneel2": st.update(z=.36*L+s.ank, y=-.12*L, pit=6, sp=8, feet=[(hw*.9, -.42*L, .0, 4, 78), (-hw*.9, -.42*L, .0, -4, 78)])
        elif n == "crouch": st.update(z=.50*L, y=-.10*L, pit=30, sp=22, feet=[(hw*1.3, .16*L, 0, 14, 0), (-hw*1.3, -.10*L, 0, -14, 22)])
        elif n == "lean": st.update(pit=20, sp=12, y=-.06*L, feet=[(hw*1.2, .02, 0, 8, 0), (-hw*1.2, -.05, 0, -8, 0)])
        elif n == "leanback": st.update(pit=-7, sp=8, y=-.05*L, z=s.pz-.05*L, feet=[(hw, .18*L, 0, 8, 0), (-hw*.6, .24*L, 0, -12, 0)])
        elif n in ("lie", "sleep"): st.update(z=seat+.055*s.H, pit=-90, sp=6, feet=[(hw*1.3, L*.985, seat, 6, -72), (-hw*1.3, L*.985, seat, -6, -72)], lie=1)
        elif n in ("fallen", "side"): st.update(z=.075*s.H, pit=-78, sp=14, feet=[(hw*1.8, L*.93, .0, 25, -60), (-hw*1.4, L*.62, .0, -10, 0)], lie=1)
        elif n == "situp": st.update(z=seat+.055*s.H, pit=-24, sp=30, feet=[(hw*1.3, L*.985, seat, 6, -72), (-hw*1.3, L*.985, seat, -6, -72)], lie=.3)
        elif n == "bend": st.update(pit=48, sp=28, y=-.10*L)
        elif n == "ride": st.update(z=seat+.052*s.H, pit=16, sp=16, feet=[(hw*.9, .10*L, .22*L, 2, 0), (-hw*.9, .16*L, .02*L, -2, 0)])
        return st
    def jump(s, t):
        z = 0
        for a in s.hits:
            x = (t-a["t0"])/a["dur"]
            if a["name"] == "jump" and .25 < x < .8: z += a.get("amt", 1)*.32*4*(x-.25)*(.8-x)/.3025
        return z
    def torso(s, t):
        """current blended body pose"""
        g = s._at(t); b = s.base(g["pose"])
        if g["k"] == "hold" or t >= g["t1"]: return b, 1, g
        a = s.base(g["pose0"]); k = ss(g["t0"], g["t1"], t) if g["k"] == "pose" else ss(g["t0"], g["t0"]+.5, t); o = {x: mix(a[x], b[x], k) for x in ("z", "y", "pit", "sp", "roll", "kn")}; o["lie"] = mix(a.get("lie", 0), b.get("lie", 0), k); o["fa"], o["fb"], o["k"] = a["feet"], b["feet"], k
        if g["pose"][0] in ("sit", "lie") or g["pose0"][0] in ("sit", "lie"): o["sp"] += 16*math.sin(math.pi*k); o["pit"] += 14*math.sin(math.pi*k)*(g["pose"][0] == "sit" or g["pose0"][0] == "sit")
        o["feet"] = None; return o, k, g
    def head_pos(s, t):
        """approximate eye position in the world (used for framing and eyelines)"""
        pos, yaw, g, u = s.root(t); b, k, _ = s.torso(t); up = s.eye-s.pz; tilt = R(b["pit"]+b["sp"]*.6); f = fwd(yaw); run = 1 if u is not None and g.get("run") else 0
        return pos+f*(b["y"]+math.sin(tilt)*up+.045*s.H)+V((0, 0, b["z"]+math.cos(tilt)*up-(.03*s.H if run else 0)))
    def chest_pos(s, t): p = s.head_pos(t); q, y, _, _ = s.root(t); b, _, _ = s.torso(t); return p.lerp(q+V((0, 0, b["z"])), .42)

    # ---------------- attention
    def _dir(s, to, t, eye):
        """target -> (yaw, pitch) in world terms, relative yaw for named directions"""
        pos, yaw, _, _ = s.root(t); W = dict(front=(0, 0), down=(0, 38), up=(0, -34), left=(48, 4), right=(-48, 4), away=(75 if s.seed % 2 else -75, 6), away2=(-60 if s.seed % 2 else 60, 8), floor=(0, 50), hands=(0, 42), back=(150, 0), side=(32, 8))
        if isinstance(to, str) and to in W: a, p = W[to]; return yaw+R(a), R(p)
        q = s.world.point(to, t) if not isinstance(to, (list, tuple)) else V(to)
        if q is None: return yaw, 0
        d = q-eye; return yaw_of(d), -math.atan2(d.z, max(.05, math.hypot(d.x, d.y)))
    def gaze(s, t, lag, dur):
        eye = s.head_pos(t); _, yaw, _, _ = s.root(t); cur = (yaw, R(2))
        L = [dict(t0=-1e9, to=s.spec["start"].get("look", "front"))]+s.looks; out = cur
        for i, a in enumerate(L):
            if a["t0"]+lag > t: break
            y, p = s._dir(a["to"], t, eye); y = yaw+max(-2.4, min(2.4, wrap(y-yaw))); k = 1 if i == 0 else ss(a["t0"]+lag, a["t0"]+lag+a.get("dur", dur), t); out = (mix(out[0], y, k), mix(out[1], p, k))
        return out

    # ---------------- arms
    def arm_state(s, sd, t, g, u, talk):
        side = 1 if sd == "l" else -1; cur = {k: (v.copy() if isinstance(v, Vector) else v) for k, v in HANG.items()}; cur["fing"] = None; cur["fw"] = 0.0; cur["tgt"] = None; cur["tw"] = 0.0; cur["idx"] = cur["curl"]; pose = s._at(t)["pose"][0]
        cur["pos"].x += .012*nz(t, 11+side, .3); cur["pos"].y += .02*nz(t, 13+side, .25)
        def lay(q, w, tgt=None, fing=None, idx=None):
            if w <= 0: return
            for k in ("pos", "pole", "palm"): cur[k] = cur[k].lerp(q[k], w)
            f = fing or q["fing"]
            if f is not None: cur["fing"] = f.copy() if cur["fing"] is None or cur["fw"] < .02 else cur["fing"].lerp(f, w)
            cur["fw"] = mix(cur["fw"], 1 if f is not None else 0, w); cur["curl"] = mix(cur["curl"], q["curl"], w); cur["idx"] = mix(cur["idx"], q["curl"] if idx is None else idx, w); cur["clav"] = mix(cur["clav"], q["clav"], w); cur["yaw"] = mix(float(cur["yaw"]), float(q["yaw"]), w)
            if tgt is not None: cur["tgt"] = tgt if cur["tgt"] is None else cur["tgt"].lerp(tgt, w); cur["tw"] = mix(cur["tw"], 1, w)
            else: cur["tw"] *= 1-w
        _, wp, _ = s.torso(t)
        rest = {"sit": "lap", "slouch": "lap", "floor": "knees", "hugknees": "knees", "kneel": "lap", "kneel2": "lap", "crouch": "knees", "lean": "work", "leanback": "crossed", "situp": "lap", "ride": "push"}
        g0 = s._at(t); a, b = rest.get(g0.get("pose0", g0["pose"])[0]), rest.get(pose)
        if a and wp < 1: lay(ARMS[a], 1-wp if a != b else 1)
        if b:
            on = None
            if pose == "kneel2": p0, y0, _, _ = s.root(t); on = p0+fwd(y0)*.19*s.leg+rz(y0)@V((side*s.hw*1.3, 0, 0))+V((0, 0, .51*s.leg+s.ank))      # on the thigh itself, however far the back leans
            lay(ARMS[b], wp if a != b or wp >= 1 else 1, on)
        if u is not None:
            w = min(1, ss(0, .8, u) if g["es"] else 1, ss(0, .8, g["N"]-u) if g["ee"] else 1); lead = 1 if ("l" if s.seed % 2 else "r") == sd else -1; sw = lead*math.cos(math.pi*u); amp = dict(run=.34, sprint=.42, sneak=.08, slow=.13, march=.34).get(g["style"], .23)
            q = dict(HANG); q["pos"] = V((.12, .10+sw*amp, -.93+.14*abs(sw)*amp*2))
            if g["run"]: q["pos"] = V((.10-.10*max(0, sw), .22+sw*amp, -.46+.20*sw)); q["pole"] = V((.45, -1, -.2)); q["curl"] = .8; q["yaw"] = False
            if g["style"] == "sneak": q["pos"] = V((.12, .34+sw*amp, -.45)); q["palm"] = V((-.3, .4, -1)); q["curl"] = .3
            lay(q, w)
        if talk[0] > 0 and pose not in ("lie", "sleep", "fallen"):   # conversational hands: beats follow the voice
            am, en, emo = talk; act = .5+.5*nz(t, 31+3*side, .45)*1.6; lead = 1 if (s.seed+int(t/2.7)) % 2 == (side > 0) else .35; w = am*max(0, min(1, act))*lead*(1.15 if emo in ("angry", "excited", "shout", "laugh") else .75 if emo in ("sad", "tired", "whisper", "tender", "quiet") else .95)
            q = dict(ARMS["talk"]); q["pos"] = q["pos"]+V((.09*nz(t, 41+side, 1.1), .10*nz(t, 43+side, 1.0), .10*nz(t, 47+side, 1.5)+.16*en)); q["palm"] = q["palm"]+V((0, .3*nz(t, 51+side, .8), .5*nz(t, 53+side, .7))); lay(q, min(.92, w))
        for a in s.arms:
            if a["t0"] > t: break
            q = ARMS.get(a["name"]); wh = a.get("side", "both" if a["name"] in TWO or a["name"] == "reach" and a.get("both") else "r"); e = a.get("in", .45); t1 = a.get("t1"); w = ss(a["t0"], a["t0"]+e, t)*(1 if t1 is None else 1-ss(t1, t1+a.get("out", .5), t))
            if w <= 0: continue
            if a["name"] == "relax":   # drop everything started before
                lay(HANG, w); continue
            other = wh not in (sd, "both")
            if other:
                if a["name"] == "think": q = ARMS["support"]
                else: continue
            tl = t-a["t0"]
            if a["name"] in ("reach", "touch", "grab", "point", "pointat"):
                pt = a.get("to"); tg = s.world.point(pt, t) if not isinstance(pt, (list, tuple)) else V(pt)
                if a["name"] in ("point", "pointat"):
                    if tg is None: q = dict(ARMS["point"]); lay(q, w, idx=0)
                    else: cur["ptdir"] = (tg, w); lay(ARMS["point"], w, idx=0); 
                elif tg is not None:
                    r_ = rz(s.root(t)[1]); tg = tg+r_@V((side*a.get("spread", .07 if wh == "both" else 0)+.008*nz(t, 61+side, .8), 0, a.get("dz", 0)+.006*nz(t, 63+side, .7)))
                    q = dict(ARMS["work"]); q["curl"] = a.get("curl", .3); lay(q, w, tg)
                continue
            if q is None: continue
            q = dict(q); q["pos"] = q["pos"].copy()
            if a["name"] == "wave": x = math.sin(tl*11); q["pos"].x += .10*x; q["fing"] = V((.45*x, .05, 1))
            elif a["name"] == "clap": q["pos"].x -= .06*math.sin(tl*17+0*side)
            elif a["name"] in ("work", "write", "type"): q["pos"] += V((.07*nz(t, 71+side, 1.1), .07*nz(t, 73+side, .9), .04*nz(t, 75+side, 1.6))); q["curl"] = .5+.25*nz(t, 77+side, 1.3)
            elif a["name"] == "cheer": q["pos"].z += .05*math.sin(tl*12)
            elif a["name"] == "scratch": q["pos"].z += .02*math.sin(tl*22)
            elif a["name"] == "crossed" and sd == "r": q["pos"] = V((-.46, .40, -.34))
            elif a["name"] == "push": q["pos"] = V((.02, .45, -.10)).lerp(q["pos"], ss(.22, .36, tl)*(1-ss(.5, .8, tl)))
            lay(q, w)
        return cur

    # ---------------- full solve in armature space
    def solve(s, t, st=None):
        """pose at time t. st: state of the body physics (taken from the simulation unless the simulation itself is asking)"""
        Z = (st or s.sim.at(t)).v
        pos, yaw, g, u, feet = s.feet(t); b, wp, _ = s.torso(t); h = s.h; T = {}; W = {}; Ry = rz(yaw); inv = rz(-yaw); O = V((0, 0, s.sole)); loc = lambda p: inv@(p-pos)+O
        say = s._speech(t); talk = (say["on"], say["env"], say["emo"]); gy, gp = s.gaze(t, .08, .42); ey, ep = s.gaze(t, 0, .13); hy = wrap(gy-yaw); hp = gp; lie = b.get("lie", 0)
        # one-shot body gestures
        X = dict(nod=0, shake=0, jump=0, bounce=0, tilt=0, shr=0, rec=0, duck=0)
        for a in s.hits:
            x = (t-a["t0"])/a["dur"]
            if 0 < x < 1:
                e = math.sin(math.pi*x); n = a["name"]; m = a.get("amt", 1)
                if n == "nod": X["nod"] += 13*m*math.sin(2*math.pi*x*a.get("n", 2))*e
                elif n == "shake": X["shake"] += 17*m*math.sin(2*math.pi*x*a.get("n", 2))*e
                elif n == "jump": X["jump"] += m*.32*max(0, 4*(x-.25)*(.8-x)/.3025 if .25 < x < .8 else 0); X["duck"] += .10*s.leg*(ss(0, .15, x)-ss(.2, .27, x)+ss(.78, .85, x)-ss(.88, 1, x))*2
                elif n == "laugh": X["bounce"] += e*2.2*m*math.sin(t*26); X["nod"] -= 6*e
                elif n == "sob": X["bounce"] += e*1.8*m*math.sin(t*19); X["nod"] += 14*e
                elif n == "tilt": X["tilt"] += 12*m*e
                elif n == "sigh": X["shr"] += 5*math.sin(math.pi*min(1, x*1.6))-3*e; X["nod"] += 7*ss(.4, .7, x)*(1-ss(.8, 1, x))
                elif n == "flinch": X["rec"] += -13*m*ss(0, .18, x)*(1-ss(.5, 1, x)); X["duck"] += .07*s.leg*ss(0, .2, x)*(1-ss(.5, 1, x))
                elif n == "stumble": X["rec"] += 20*m*math.sin(math.pi*x*1.6)*(1-x)
                elif n == "shove": X["rec"] += -20*m*ss(0, .2, x)*(1-ss(.45, 1, x))
        # pelvis
        run = bool(u is not None and g["run"]); mv = 0
        if u is not None: mv = min(1, ss(0, 1, u) if g["es"] else 1, ss(0, 1, g["N"]-u) if g["ee"] else 1)
        breath = math.sin(Z[19])*(1+1.7*Z[20]); still = 1-mv; up = (1-min(1, lie))*(b["feet"] is None); fear = max([body.FEAR.get(q["name"], 0) for q in s.moods if q["t0"] <= t][-1:]+[body.FEAR.get(say["emo"], 0)*say["on"], body.FEAR.get(s.spec["start"].get("mood"), 0) if not any(q["t0"] <= t for q in s.moods) else 0])
        w0, w1, wk = body.stance(s.seed, t); shift = mix(w0, w1, wk)*still*up*min(1, s.live)*(1 if "pos" in g and u is None else 0); sway = (body.drift(t, 1+s.seed)*1.5*s.live*s.kid+1.55*shift)*still*(1-lie); trem = lambda k, f=7.3: nz(t, k+s.seed, f)*(.16+1.5*fear)*s.live      # muscles never hold perfectly still
        lead = 1 if s.seed % 2 else -1; ph = lead*math.cos(math.pi*(u or 0)); bob = (.5-.5*math.cos(2*math.pi*(u or 0)))
        lean = mv*dict(run=11, sprint=17, sneak=20, slow=0, march=0).get(g.get("style"), 3)+X["rec"]
        pz = b["z"]-X["duck"]+X["jump"]+mv*(.020*s.leg*(bob-.7) if not run else .055*s.leg*(bob-.9)); py = b["y"]
        if g.get("style") == "sneak": pz -= .10*s.leg*mv
        lag, bal, hdl = (inv@V((Z[i], Z[i+1], 0)) for i in (0, 2, 21)); soft = .25+.75*up; pz += max(-.10, min(.03, Z[4]))*(soft if lie < .5 else 0)-.007*s.leg*abs(shift)
        pel = V((.022*s.H*sway+mv*.012*s.H*math.sin(math.pi*(u or 0))*lead+bal.x*s.leg*.42*up, -py+bal.y*s.leg*.42*up+.006*s.H*body.drift(t, 63+s.seed)*still*s.live*up, pz))+O
        def tip(q, k):      # lean towards a direction given as a horizontal vector (radians)
            n = q.length*k; return Matrix.Rotation(n, 3, V((-q.y, q.x, 0))) if n > 1e-5 else Matrix.Identity(3)
        tpel = R(b["pit"]+lean*.45+.6*sway); Rp = rz(R(7*ph*mv*(-1)))@rx(tpel)@ry(R(-2.2*sway+3*mv*math.sin(math.pi*(u or 0))*lead*(-1))); Rp = tip(bal, .5)@Rp
        # turn the chest towards a target that is far to the side
        tw = max(-R(32), min(R(32), hy*.36))*(1-lie*.8)*(1-.5*mv)+R(7*ph*mv*.9)+R(3.2*body.drift(t, 5+s.seed)*s.live)+Z[5]*(1-lie)
        F = {}   # feet in armature space
        for sd in "lr":
            fp, fy, pit, lift = feet[sd]; p = loc(fp); p.z += lift+X["jump"]; fr = [p, wrap(fy-yaw), pit]; i = 0 if sd == "l" else 1
            def spec(q): return [V((q[0], -q[1], q[2]))+O, R(q[3]), q[4]]
            if b["feet"]: fr = spec(b["feet"][i])
            elif "fa" in b:
                A = spec(b["fa"][i]) if b["fa"] else fr; B = spec(b["fb"][i]) if b["fb"] else fr; k = b["k"]; d = (A[0]-B[0]).length; q = min(1, d/.15); fr = [A[0].lerp(B[0], k)+V((0, 0, .06*q*math.sin(math.pi*k))), mix(A[1], B[1], k), mix(A[2], B[2], k)+12*q*math.sin(math.pi*k)]
            if up and u is None and s.live:      # the resting foot slides forward, its heel comes up
                sg = 1 if sd == "l" else -1; o = lambda w: max(0, -w*sg); r0, r1 = o(w0), o(w1); r_ = mix(r0, r1, wk)*still*up*min(1, s.live); fr[0] = fr[0]+rz(fr[1])@V((sg*.010*r_*s.H, -.030*r_*s.H, .016*abs(r1-r0)*math.sin(math.pi*wk)*still)); fr[1] += R(5*sg*r_); fr[2] += 7*max(0, r_-.6)+9*abs(r1-r0)*math.sin(math.pi*wk)*still
            F[sd] = fr
        legs = {}
        for sd, (p, fy, pit) in F.items():
            piv = V((0, -s.fb, 0)) if pit > 0 else V((0, s.fh, 0)); legs[sd] = p+rz(fy)@(piv+rx(R(pit))@(V((0, 0, s.ank))-piv))
        # keep both ankles within reach: lower the pelvis rather than stretch a leg
        for _ in range(2):
            for sd, a in legs.items():
                hip = pel+Rp@(h["thigh_"+sd]-h["pelvis"]); d = V((a.x-hip.x, a.y-hip.y)).length; mx = s.leg*.994; dz = hip.z-a.z; ok = math.sqrt(max(.01, mx*mx-d*d))
                if dz > ok and lie < .5 and not (run and feet[sd][3] > .03): pel.z -= dz-ok
        rots = {"pelvis": Rp}; sp = b["sp"]+lean*.55+X["bounce"]+1.15*breath+(3 if say["on"] and not lie else 0)*(say["env"]*1.2-.2)+1.5*nz(t, 7+s.seed, .3)
        # reach further than the arm: bend the spine
        cur = {sd: s.arm_state(sd, t, g, u, talk) for sd in "lr"}; bend = 0
        for i, sd in enumerate("lr"):      # inertia of the arms: loose ones swing, busy ones overshoot a little
            c = cur[sd]; s.raw[sd] = tuple(c["pos"]); side = 1 if sd == "l" else -1; w = ss(.70, .90, -c["pos"].z)*(1-c["tw"])*(1-lie); q = inv@V((Z[6+2*i], Z[7+2*i], 0)); k = 0 if "ptdir" in c else 1-c["tw"]; c["pos"] = c["pos"]+V((side*q.x*w, -q.y*w, 0))+V(Z[10+3*i:13+3*i])*k+V((trem(91+side), trem(93+side), trem(95+side)))*.012*(1-.6*c["tw"])
        for sd, c in cur.items():
            if c["tgt"] is not None and c["tw"] > .01:
                sh = pel+Rp@(h["upperarm_"+sd]-h["pelvis"]); d = (loc(c["tgt"])-sh); far = d.length-.90*s.arm
                if far > 0: bend = max(bend, min(46, math.degrees(far/(.30*s.H))*1.05)*c["tw"]*(1 if d.y < 0 else 0)); 
        sp += bend
        for i, n in enumerate(("spine_01", "spine_02", "spine_03")): f = (i+1)/3; rots[n] = tip(lag, f*.9)@tip(bal, .5+.3*f)@rz(tw*f)@rx(tpel+R(sp*f))@ry(R(1.9*sway*f+.25*trem(83, 5)))
        ctw = tw; hyr = max(-R(72), min(R(72), wrap(hy-ctw)*.86)); hpr = max(-R(38), min(R(44), hp*.72))
        if lie > .5: Hd = rots["spine_03"]@rz(hyr*.5)@rx(R(12)+hpr*.2)
        else: Hd = rz(ctw+hyr)@rx(hpr+R(X["nod"]+1.8*nz(t, 9+s.seed, .4)+(4.5*say["env"]*nz(t, 15, 1.7)-2.2*say["beat"])*say["on"]))@ry(R(X["tilt"]+2.6*nz(t, 17+s.seed, .35)+3*nz(t, 19, .8)*say["on"])); Hd = tip(lag, .45)@tip(hdl, 1)@rz(R(X["shake"]+3.5*nz(t, 21, .9)*say["on"]+1.6*body.drift(t, 27+s.seed)*s.live+trem(85)))@rx(R(1.3*body.drift(t, 29+s.seed)*s.live+trem(87)))@Hd
        rots["head"] = Hd; rots["neck_01"] = rots["spine_03"].to_quaternion().slerp(Hd.to_quaternion(), .45).to_matrix(); C = rots["spine_03"]; limb = {}
        def two(a, bb, c, tgt, pole, rp, root):
            l1 = (h[bb]-h[a]).length; l2 = (h[c]-h[bb]).length; v = tgt-root; d = max(abs(l1-l2)*1.02+.01, min(v.length, (l1+l2)*.9985)); uu = v.normalized() if v.length > 1e-6 else V((0, 0, -1)); po = pole-uu*pole.dot(uu); po = po.normalized() if po.length > 1e-4 else uu.orthogonal()
            A = math.acos(max(-1, min(1, (l1*l1+d*d-l2*l2)/(2*l1*d)))); k = root+uu*l1*math.cos(A)+po*l1*math.sin(A); e = root+uu*d
            for n0, n1, q0, q1 in ((a, bb, root, k), (bb, c, k, e)): rd = h[n1]-h[n0]; limb[n0] = basis(q1-q0, (q1-q0).cross(po))@basis(rd, rd.cross(rp)).transposed()
            return k, e
        def put(n, Rm, p): W[n] = Matrix.Translation(p)@Rm.to_4x4()@Matrix.Translation(-h[n])@s.rest[n]; T[n] = (Rm, p)
        def att(pn, n): Rm, p = T[pn]; return p+Rm@(h[n]-h[pn])
        if "Root" in s.rest: W["Root"] = s.rest["Root"].copy(); T["Root"] = (Matrix.Identity(3), h["Root"])
        put("pelvis", Rp, pel)
        for a, c in (("pelvis", "spine_01"), ("spine_01", "spine_02"), ("spine_02", "spine_03"), ("spine_03", "neck_01"), ("neck_01", "head")): put(c, rots[c], att(a, c))
        for sd in "lr":
            side = 1 if sd == "l" else -1; p, fy, pit = F[sd]; f = "foot_"+sd; hip = att("pelvis", "thigh_"+sd); v = (legs[sd]-hip).normalized(); kd = rz(mix(fy, 0, .35))@V((side*(.12+b["kn"]*1.3), min(v.z, -.05), max(-.2, -v.y)))
            if lie: kd = kd.lerp(V((side*.15, 0, 1)), min(1, lie))
            two("thigh_"+sd, "calf_"+sd, f, legs[sd], kd, V((0, -1, 0)), hip); put("thigh_"+sd, limb["thigh_"+sd], hip); put("calf_"+sd, limb["calf_"+sd], att("thigh_"+sd, "calf_"+sd))
            Rf = rz(fy-s.splay*side)@rx(R(pit)); put(f, Rf, att("calf_"+sd, f)); put("ball_"+sd, rz(fy-s.splay*side)@rx(R(pit*(.2 if pit > 0 else 1))), att(f, "ball_"+sd))
        for sd in "lr":
            side = 1 if sd == "l" else -1; c = cur[sd]; cl, ua, la, ha = "clavicle_"+sd, "upperarm_"+sd, "lowerarm_"+sd, "hand_"+sd; m3 = lambda v: V((side*v.x, -v.y, v.z)); fr = C
            if c["yaw"] > 0: fr = C.to_quaternion().slerp(rz(ctw).to_quaternion(), c["yaw"]*(1-min(1, lie))).to_matrix()
            raise_ = max(0, c["pos"].z+.1)*16+c["clav"]+(1.7+1.2*Z[20])*breath+X["shr"]; put(cl, C@ry(R(-side*raise_))@rz(R(-side*max(0, c["pos"].y-.55)*22)), att("spine_03", cl)); sh = att(cl, ua); tgt = sh+fr@(m3(c["pos"])*s.arm); fing = fr@m3(c["fing"]) if c["fing"] is not None else None; palm = fr@m3(c["palm"])
            if c["tgt"] is not None and c["tw"] > 0: tgt = tgt.lerp(loc(c["tgt"])-(V((0, -1, 0))*.075*s.H*.55), c["tw"])
            if "ptdir" in c:
                d = (loc(c["ptdir"][0])-sh).normalized(); w = c["ptdir"][1]; tgt = tgt.lerp(sh+d*s.arm*.96, w); fing = d if fing is None else fing.lerp(d, w)
            k, e = two(ua, la, ha, tgt, fr@m3(c["pole"]), V((0, 1, -.15)), sh); put(ua, limb[ua], sh); fa = (e-k).normalized(); f0, n0, B0 = s.fing[sd]; fd = fa if fing is None else fa.lerp(fing.normalized(), c["fw"]*.85)
            if fd.length < .2: fd = fa
            if fd.normalized().dot(fa) < .25: fd = (fd.normalized()+fa*(.35-fd.normalized().dot(fa))).normalized()      # wrists only bend so far
            Rh = basis(fd, palm)@B0.transposed(); q0 = limb[la]@n0; q0 -= fa*q0.dot(fa); q1 = Rh@n0; q1 -= fa*q1.dot(fa); a = 0
            if q0.length > .1 and q1.length > .1: a = math.atan2(q0.cross(q1).dot(fa), q0.dot(q1))
            put(la, Matrix.Rotation(a*.55, 3, fa)@limb[la], att(ua, la)); put(ha, Rh, att(la, ha)); s.hand[sd] = (Rh, att(la, ha))
        if "hair" in s.rest: q = V(Z[16:19]); put("hair", T["head"][0]@(Matrix.Rotation(q.length, 3, q) if q.length > 1e-5 else Matrix.Identity(3)), att("head", "hair"))
        s.eyes = {}
        for sd in "lr":
            n = "eye_"+sd
            if n not in s.rest: continue
            HR, _ = T["head"]; q = HR.transposed()@(rz(wrap(ey-yaw))@rx(ep)@V((0, -1, 0))); sy, sp_ = s._saccade(t); ay = max(-R(26), min(R(26), yaw_of(q)))+sy; ap = max(-R(20), min(R(22), -math.asin(max(-1, min(1, q.z)))))+sp_; put(n, HR@rz(ay)@rx(ap), att("head", n)); s.eyes = dict(y=math.degrees(ay), p=math.degrees(ap))
        for n in s.order:
            if n in W: continue
            pn = s.par[n]; m = W[pn]@s.rest[pn].inverted()@s.rest[n]; fn = n.split("_")[0]
            if fn in ("index", "middle", "ring", "pinky", "thumb"):
                sd = n[-1]; c = cur[sd]; k = c["idx"] if fn == "index" else c["curl"]; k = min(1, max(0, k+dict(index=-.05, middle=0, ring=.05, pinky=.09, thumb=0)[fn]*(1-k)+(.10*nz(t, 81+len(n)+s.seed, .5)+.07*nz(t, 82+len(n)+ord(sd), 1.7)*fear)*s.live*s.kid)); j = int(n.split("_")[1]); ang = (62, 88, 58)[j-1]*k if fn != "thumb" else (18, 30, 40)[j-1]*k
                f0, n0, _ = s.fing[sd]; ax = s.rest[n].inverted().to_3x3()@(f0.cross(n0)); m = m@Matrix.Rotation(R(ang), 4, ax)
            W[n] = m
        s.say = say; return pos, yaw, W

    # ---------------- face
    def _saccade(s, t):
        x = (t+s.seed)/.62; i = int(math.floor(x)); q = lambda j: body._rand(s.seed, "eye", j-(body._rand(s.seed, "e", j).random() < .45)); f = lambda j: (q(j).gauss(0, 1), q(j+977).gauss(0, 1), q(j//4+31).random()); a, b_ = f(i-1), f(i); k = ss(0, .07, x-i)      # quick jumps between the eyes and mouth of whoever is watched; now and then a glance aside
        far = lambda c: 1+(4.2*s.live if c[2] < .13 and not s.say["on"] else 0) if hasattr(s, "say") else 1; return R(1.15)*mix(a[0]*far(a), b_[0]*far(b_), k), R(.8)*mix(a[1]*far(a), b_[1]*far(b_), k)
    def _speech(s, t):
        for a in s.says:
            if a["t0"]-.12 <= t <= a["t0"]+a["dur"]+.35:
                x = t-a["t0"]; e = a["env"]; i = int(x*50); en = min(1, (sum(e[max(0, i-3):i+4])/7 if 0 <= i < len(e) else 0)/.16); on = ss(-.12, .12, x)*(1-ss(a["dur"], a["dur"]+.35, x)); sl = sum(e[max(0, i-20):i+20])/40/.16 if 0 <= i < len(e) else 0
                return dict(on=on, env=en, beat=max(0, min(1, en-sl)), emo=a.get("emo", "neutral"), a=a, x=x)
        return dict(on=0, env=0, beat=0, emo="neutral", a=None, x=0)
    def face(s, t):
        o = {}; add = lambda k, v: o.__setitem__(k, o.get(k, 0)+v); sp = s.say
        M = [dict(t0=-1e9, name=s.spec["start"].get("mood", "neutral"), w=1)]+s.moods; w = [0]*len(M); r = 1
        for i in range(len(M)-1, -1, -1): k = ss(M[i]["t0"], M[i]["t0"]+M[i].get("in", .4), t); w[i] = r*k; r *= 1-k
        for a, k in zip(M, w):
            if k > .003:
                for n, v in MOODS.get(a["name"], {}).items(): add(n, v*k*a.get("w", 1)*(.5 if n.startswith(MOUTH) and sp["on"] > .5 else 1 if not n.startswith(MOUTH) else 1-.5*sp["on"]))
        for i, n in enumerate(("eyeSquintLeft", "eyeSquintRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "browDownLeft", "browDownRight", "mouthSmileLeft", "mouthSmileRight", "mouthLeft", "mouthRight", "mouthPressLeft", "mouthPressRight", "noseSneerLeft", "noseSneerRight", "cheekSquintLeft")): add(n, max(-.05, .16*nz(t, 91+i//2*2+.2*(i % 2)+s.seed, .55))*s.live*(1-.7*sp["on"] if n.startswith("mouth") else 1))      # a face at rest keeps changing
        if sp["a"]:
            a = sp["a"]; k_ = a["t0"]
            if k_ not in s.lips: s.lips[k_] = lips.track(a["vis"], a["env"], a["dur"])
            sh, jaw, shut = lips.at(s.lips[k_], sp["x"]); gain = dict(shout=1.25, angry=1.12, excited=1.1, whisper=.85, quiet=.88, sad=.88, tired=.82).get(sp["emo"], 1)
            for n in o:      # a mood may colour the mouth but never keep it from closing
                if n.startswith(MOUTH): o[n] *= 1-(.9 if n in ("jawOpen", "mouthOpen") or "Upper" in n or "Lower" in n else .25)*shut
            for v in range(1, 22):
                if sh[v] > .004: add("V%02d" % v, float(sh[v])*(1.0 if v in (18, 21) else 1.04*gain))
            add("jawOpen", (.24*jaw+.05*sp["env"]*(1-shut))*gain); add("browInnerUp", .22*sp["beat"]); add("browOuterUpLeft", .16*sp["beat"]); add("browOuterUpRight", .16*sp["beat"])
        for a in s.hits:
            x = (t-a["t0"])/a["dur"]
            if 0 < x < 1 and a["name"] == "laugh": add("jawOpen", .22*abs(math.sin(t*13))*math.sin(math.pi*x)); add("mouthSmileLeft", .4*math.sin(math.pi*x)); add("mouthSmileRight", .4*math.sin(math.pi*x))
        # blinks: one per irregular slot, plus one on every change of eyeline
        P_ = 3.4+(s.seed % 7)*.16; i = math.floor(t/P_); bl = 0
        for j in (i-1, i):
            tb = (j+.5+.42*nz(j*1.7, 33+s.seed)*1.6)*P_; bl = max(bl, 1-min(1, abs(t-tb)/.085))
        for a in s.looks: bl = max(bl, .85*(1-min(1, abs(t-a["t0"]-.09)/.09)))
        if s.spec.get("noblink"): bl = 0
        e = getattr(s, "eyes", {})
        for sd in ("Left", "Right"):
            o["eyeBlink"+sd] = min(1, max(o.get("eyeBlink"+sd, 0), bl)+max(0, e.get("p", 0))*.014); 
            if e.get("p", 0) < 0: add("eyeLookUp"+sd, -e["p"]/22)
        return o

    # ---------------- keyframes
    def key(s, f, t, first, blur=True):
        pos, yaw, W = s.solve(t); rig = s.rig; rig.location = pos-V((0, 0, s.sole)); rig.rotation_euler = (0, 0, yaw)
        if blur: rig.keyframe_insert("location", frame=f); rig.keyframe_insert("rotation_euler", frame=f)
        for n in s.order:
            pb = rig.pose.bones[n]; p = s.par[n]; m = (W[p]@s.rest[p].inverted()@s.rest[n]).inverted()@W[n] if p else s.rest[n].inverted()@W[n]; q = m.to_quaternion()
            if not first and q.dot(pb.rotation_quaternion) < 0: q = -q
            pb.rotation_quaternion = q
            if blur: pb.keyframe_insert("rotation_quaternion", frame=f)
            if n == "pelvis":
                pb.location = m.translation
                if blur: pb.keyframe_insert("location", frame=f)
        fc = s.face(t)
        for o in s.meshes:
            kb = o.data.shape_keys.key_blocks
            for n in s.units:
                k = kb.get(n)
                if not k: continue
                v = max(0, min(1.15, fc.get(n, 0)))
                if v > 1: k.slider_max = 1.2
                if abs(k.value-v) > 1e-4 or v: k.value = v
                if blur and (v > 1e-4 or k.get("on")): k.keyframe_insert("value", frame=f)
        s.wmat = Matrix.Translation(rig.location)@rz(yaw).to_4x4(); return W
    def hand_matrix(s, sd):
        """world matrix of the grip: origin in the palm, -Y along the fingers, Z out of the back of the hand"""
        Rh, p = s.hand[sd]; f0, n0, _ = s.fing[sd]; f, n = Rh@f0, Rh@n0; o = p+f*.052*s.H+n*.022*s.H; y = -f; z = -n; x = y.cross(z); m = Matrix((x, y, z)).transposed().to_4x4(); m.translation = o; return s.wmat@m

def _smooth(P_):
    P_ = [V((*p, 0)) if len(p) == 2 else V(p) for p in P_]
    if len(P_) < 3: return P_
    Q = [P_[0]*2-P_[1]]+P_+[P_[-1]*2-P_[-2]]; out = []
    for i in range(1, len(Q)-2):
        a, b, c, d = Q[i-1:i+3]
        for k in range(12): u = k/12; out.append(.5*((2*b)+(c-a)*u+(2*a-5*b+4*c-d)*u*u+(3*b-a-3*c+d)*u**3))
    return out+[P_[-1]]
