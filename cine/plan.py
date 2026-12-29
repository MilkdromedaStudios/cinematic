"""Turns parsed scene code into self-contained shot descriptions with resolved timing, blocking and audio cues."""
import ast, copy, functools, hashlib, json, math, os, pathlib, random, re
from . import cast as castmod, sets, voice
from .lang import SceneError, parse
from .config import PRESETS
HERE = pathlib.Path(__file__).parent

@functools.lru_cache
def names(var, f="anim.py"):
    """keys of a dict literal in blender/*.py, read without importing Blender"""
    t = ast.parse((HERE/"blender"/f).read_text(encoding="utf-8")); out = set()
    for n in t.body:
        if isinstance(n, ast.Assign) and any(getattr(x, "id", "") == var for x in n.targets): out |= {k.value for k in n.value.keys} if isinstance(n.value, ast.Dict) else {k.arg for k in n.value.keywords}
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(getattr(n.value.func, "value", None), "id", "") == var: out |= {k.arg for k in n.value.keywords}
    return out
def check_colours(s, kw):
    """every colour is checked while planning, so a typo never shows up halfway through a render"""
    for k, v in kw.items():
        if (k.endswith("color") or k == "ink") and isinstance(v, str) and not re.fullmatch(r"#?[0-9a-fA-F]{6}", v) and v.lower() not in names("NAMED", "kit.py"): s.err(f"unknown colour '{v}' for {k} (#rrggbb, or {', '.join(sorted(names('NAMED', 'kit.py')))})")
POSES = {"sit": .9, "slouch": .9, "floor": 1.3, "hugknees": 1.3, "kneel": .8, "kneel2": 1.0, "crouch": .7, "lean": .6, "leanback": .8, "lie": 1.8, "sleep": 1.8, "fallen": .65, "situp": 1.0, "bend": .7, "stand": .9, "ride": .6}
WALK = {"walk": 1.0, "stroll": .75, "run": 1.0, "sprint": 1.0, "sneak": 1.0, "march": 1.0, "jog": 1.0}; SPEED = dict(walk=.80, stroll=.55, slow=.55, run=2.0, jog=1.6, sprint=2.9, sneak=.42, march=.9)
HITS = {"nod": 1.0, "shake": 1.1, "laugh": 1.7, "sob": 2.2, "jump": .9, "tilt": 1.3, "sigh": 1.5, "flinch": .9, "stumble": 1.0, "shove": .9}
SHORT = {"wave": 1.8, "shrug": 1.0, "point": 1.7, "pointat": 1.7, "clap": 1.8, "facepalm": 1.6, "scratch": 1.4, "cheer": 1.8, "shield": 1.2, "gasp": 1.3, "push": .75, "fist": .8, "highfive": .8, "present": 1.8, "raise": 1.6, "heart": 1.6}
PEOPLE_VERBS = {"to", "toward", "towards", "at", "the", "on", "with", "into", "from", "up", "down_", "feels", "looks", "is", "by"}

def rng_of(*a): return random.Random(int(hashlib.sha1(repr(a).encode()).hexdigest()[:8], 16))

class Planner:
    def __init__(s, stmts, base=".", opts=None, tts=True):
        s.st, s.base, s.o, s.tts = stmts, base, opts or {}, tts; s.movie = dict(title="Untitled", fps=24.0, quality=None); s.cast = {}; s.shots = []; s.cur = None; s.scene = None; s.line = None; s.cues = []; s.nscene = 0; s.pending = []; s.warn = []
    def err(s, m): raise SceneError(m, s.line and s.line["line"], s.line and s.line["src"])
    def num(s, v, what="value"):
        try: return float(str(v).rstrip("s"))
        except ValueError: s.err(f"{what} should be a number, got '{v}'")

    # ------------------------------------------------ entry
    def run(s):
        say = [x for x in s.st if x["op"] == "say"]
        for x in s.st:           # cast first, so voices are known before anything is timed
            s.line = x
            if x["op"] == "cast": s.op_cast(x)
            elif x["op"] == "movie": s.op_movie(x)
        s.lines = [s._voice_req(x) for x in say]
        if s.tts: _warm([r for r in s.lines if r])
        for x in s.st:
            s.line = x
            if x["op"] in ("cast", "movie"): continue
            getattr(s, "op_"+x["op"], s.op_unknown)(x)
        s.close(); s.line = None
        if not s.shots: raise SceneError("no shots found. A minimal film: `cast ann = woman` / `scene kitchen` / `set ann table` / `shot ms ann` / `ann: Hello!`")
        return s
    def op_unknown(s, x): s.err(f"'{x['op']}' cannot be used here")
    def op_movie(s, x):
        if x["args"]: s.movie["title"] = " ".join(x["args"])
        for k, v in x["kw"].items():
            if k in ("fps",): s.movie[k] = s.num(v, k)
            elif k == "res":
                m = re.match(r"^(\d+)x(\d+)$", v); m or s.err("res looks like 1280x720"); s.movie["res"] = (int(m[1])//2*2, int(m[2])//2*2)
            elif k in ("quality", "engine", "look", "samples", "music", "subs", "captions"): s.movie[k] = v
            else: s.err(f"unknown movie option '{k}'")
        if s.movie.get("quality") and s.movie["quality"] not in PRESETS: s.err(f"quality is one of {', '.join(PRESETS)}")
    def op_cast(s, x):
        a = [w for w in x["args"] if w != "="]
        if len(a) < 2: s.err("cast needs a name and a kind: cast maya = girl age=12 topcolor=mustard")
        kw = dict(x["kw"]); like = kw.pop("like", None)
        if like:
            if like not in s.cast: s.err(f"cast like={like}: no such character")
            kw = {**s.cast[like]["kw"], **kw}
        try: r, v = castmod.recipe(a[1], kw)
        except (KeyError, ValueError) as e: s.err(str(e).strip("'\""))
        bad = set(kw)-set(castmod.REC)-{"voice", "pitch", "speed", "fx"}; bad and s.err(f"unknown cast option '{sorted(bad)[0]}'")
        for k, V in dict(hair="HAIR", outfit="SUITS", top="TOPS", bottom="PANTS", shoes="SHOES", glasses="GLASSES", race="RACE").items():
            ok = names(V, "chars.py") | ({"none", "bald"} if k == "hair" else {"fedora01"} if k == "hat" else set())
            if k in kw and kw[k] not in ok and "_" not in kw[k]: s.err(f"unknown {k} '{kw[k]}' (one of {', '.join(sorted(ok))})")
        check_colours(s, kw); s.cast[a[0]] = dict(rec=r, voice=v, kw=kw, kind=a[1])
    def _voice_req(s, x):
        n = x["args"][0]; c = s.cast.get(n); s.line = x
        if c is None: s.err(f"'{n}' speaks but is not in the cast")
        v = c["voice"]; T = tuple(t for t in x["tags"]); a = x["kw"].get("audio")
        if a: a = os.path.join(s.base, a); os.path.isfile(a) or s.err(f"audio file not found: {a}")
        ck = "audio:" if a else ""; x["req"] = dict(text=x["args"][1], voice=v["voice"], pitch=v["pitch"]*float(x["kw"].get("pitch", 1)), speed=v["speed"]*float(x["kw"].get("speed", 1)), tags=[t for t in T if t in voice.FAST or t in voice.GAIN], fx=x["kw"].get("fx") or ("phone" if "phone" in T else "radio" if "radio" in T else "megaphone" if "megaphone" in T else v["fx"]), audio=a); return x["req"]

    # ------------------------------------------------ scene state
    def op_scene(s, x):
        s.close(); a = x["args"]; a or s.err("scene needs a set name")
        try: env = sets.resolve(a[0])
        except KeyError as e: s.err(e.args[0])
        kw = dict(x["kw"]); keep = kw.pop("keep", None); s.nscene += 1; tod = next((w for w in a[1:] if w in ("day", "noon", "afternoon", "morning", "evening", "sunset", "dusk", "night", "midnight", "dawn", "overcast", "moonrise", "later")), "day"); slug = " ".join(w for w in a[1:] if w != tod); L = {k: kw.pop(k) for k in list(kw) if k in ("exposure", "key", "rim", "fill", "dim")}; look = kw.pop("look", s.movie.get("look")); amb = kw.pop("amb", sets.SETS[env]["amb"]); 
        if "wet" in kw and kw["wet"] not in ("yes", "no"): s.num(kw["wet"], "wet")
        if tod in ("night", "midnight") and amb == "birds": amb = "crickets"
        old = s.scene; s.scene = dict(env=env, tod=tod, kw=kw, slug=slug, id=s.nscene, actors=copy.deepcopy(old["actors"]) if keep and old else {}, props=copy.deepcopy(old["props"]) if keep and old else {}, extras=[], light=L, look=look, amb=amb, verb=float(kw.pop("verb", sets.SETS[env]["verb"])))
    def need(s): s.scene or s.err("start with a scene, e.g. `scene kitchen morning`"); return s.scene
    def z(s, x, y): return sets.ground(s.scene["env"], x, y)
    def pos(s, w, dx=0, dy=0, dz=None, who=None):
        """'x,y[,z]' | mark | seat | surface | actor | prop, each optionally +dx,dy[,dz]"""
        S = s.need(); e = S["env"]; m = re.match(r"^([A-Za-z_]\w*)(?:\+(-?[\d.]+),(-?[\d.]+)(?:,(-?[\d.]+))?)?$", w)
        if not m:
            try: p = [float(q) for q in w.split(",")]
            except ValueError: s.err(f"'{w}' is not a position. Use x,y or a mark: {s._marks()}")
            if len(p) not in (2, 3): s.err(f"'{w}' is not a position")
            return [p[0]+dx, p[1]+dy, p[2] if len(p) == 3 else s.z(p[0]+dx, p[1]+dy)]
        n = m[1]; ox, oy, oz = float(m[2] or 0)+dx, float(m[3] or 0)+dy, float(m[4] or 0); A = S["actors"].get(n); M = sets.SETS[e]["marks"]
        if n in sets.SURF.get(e, {}) and not (who and n in M):
            p = sets.SURF[e][n]
            if who: return [p[0]+ox, p[1]+oy-.65, s.z(p[0], p[1]-.65)]      # people stand in front of a table, not on it
            return [p[0]+ox, p[1]+oy, p[2]+oz]
        if A: return [A["pos"][0]+ox, A["pos"][1]+oy, A["pos"][2]+oz]
        if n in S["props"]: p = S["props"][n]["pos"]; return [p[0]+ox, p[1]+oy, p[2]+oz]
        if n in M: return [M[n][0]+ox, M[n][1]+oy, s.z(M[n][0]+ox, M[n][1]+oy)+oz]
        if n in sets.SEATS.get(e, {}): p = sets.SEATS[e][n]; return [p[0]+ox, p[1]+oy, s.z(p[0], p[1])]
        b = sets.SETS[e]["bounds"]
        if n in ("left", "right"): x = b[0]+.4 if n == "left" else b[2]-.4; return [max(-9, min(9, x))+ox, oy, s.z(x, oy)]
        s.err(f"nothing called '{n}' here. Marks in {e}: {s._marks()}")
    def _marks(s): e = s.scene["env"]; return ", ".join([*sets.SETS[e]["marks"], *sets.SEATS.get(e, {}), *sets.SURF.get(e, {})])
    def tgt(s, w):
        """look/point target: keep names symbolic so that moving things are followed"""
        S = s.need()
        if w in S["actors"] or w in S["props"] or w in ("front", "down", "up", "left", "right", "away", "away2", "floor", "hands", "back", "side"): return w
        if w in ("cam", "camera"): return "cam"
        p = s.pos(w); return [p[0], p[1], p[2]+(1.2 if w in sets.SETS[S["env"]]["marks"] else 0)]
    def actor(s, n):
        S = s.need()
        if n not in s.cast: s.err(f"'{n}' is not in the cast ({', '.join(s.cast) or 'empty'})")
        if n not in S["actors"]:
            k = len(S["actors"]); x = (-1)**k*(.55+.5*(k//2)) if k else 0; S["actors"][n] = dict(pos=[x, 0, s.z(x, 0)], yaw=0, pose="stand", seat=.45, look="front", mood="neutral", arms=None, hold=None)
        return S["actors"][n]
    def yaw_to(s, a, b): return math.degrees(math.atan2(b[0]-a[0], -(b[1]-a[1])))
    def facing(s, w, frm):
        if w in ("front", "camera", "cam"): return 0
        if w in ("back", "upstage"): return 180
        if w == "left": return -90
        if w == "right": return 90
        try: return float(w)
        except ValueError: return s.yaw_to(frm, s.pos(w))
    def op_set(s, x):
        """place someone between shots: set maya sit1 face=theo pose=sit look=down mood=sad arms=crossed"""
        s.flush(); S = s.need(); a = x["args"]; a or s.err("set needs a name"); kw = x["kw"]
        for n in a[0].split(","):
            if n in S["props"]:
                p = S["props"][n]
                if len(a) > 1: p["pos"] = s.pos(a[1]); p["hold"] = None
                for k in ("yaw", "tilt", "roll", "scale"): k in kw and p.update({k: s.num(kw[k])})
                if "hold" in kw: p["hold"] = kw["hold"]; p["side"] = kw.get("side", "r")
                if "glow" in kw: p["kw"]["glow"] = kw["glow"]
                continue
            A = s.actor(n); e = S["env"]
            if len(a) > 1 and a[1] in ("off", "gone"): S["actors"].pop(n); continue
            if len(a) > 1:
                q = sets.SEATS.get(e, {}).get(a[1]); 
                if a[1] == "bed" and e in sets.BEDS and kw.get("pose") in ("lie", "sleep", "situp"): b = sets.BEDS[e]; A.update(pos=[b[0], b[1], 0], yaw=b[2], pose=kw["pose"], seat=b[3])
                elif q and kw.get("pose", "sit") in ("sit", "slouch"): A.update(pos=s.pos(a[1]), yaw=q[2], pose=kw.get("pose", "sit"), seat=q[3])
                else: A.update(pos=s.pos(a[1], who=n), pose="stand")
            if "pose" in kw: kw["pose"] in POSES or s.err(f"unknown pose '{kw['pose']}' (one of {', '.join(POSES)})"); A["pose"] = kw["pose"]
            if "seat" in kw: A["seat"] = s.num(kw["seat"])
            if "mood" in kw: A["mood"] = s.mood(kw["mood"])
            if "idle" in kw: A["idle"] = max(0, min(3, s.num(kw["idle"], "idle")))
            if "arms" in kw: A["arms"] = None if kw["arms"] == "relax" else s.armname(kw["arms"])
            if "hold" in kw: s.prop(kw["hold"]).update(hold=n, side=kw.get("side", "r")); A["arms"] = "hold" if kw.get("side") == "both" else "hold1"
        for n in a[0].split(","):       # facing after everybody stands where they should
            if n in S["actors"]:
                A = S["actors"][n]
                if kw.get("face") in s.cast and kw["face"] not in S["actors"]: A["later"] = kw["face"]      # not placed yet: turn when the shot starts
                elif "face" in kw: A["yaw"] = s.facing(kw["face"], A["pos"]); A["look"] = kw["face"] if kw["face"] in S["actors"] or kw["face"] in S["props"] else "front"
                if "yaw" in kw: A["yaw"] = s.num(kw["yaw"])
                if "look" in kw: A["look"] = s.tgt(kw["look"])
        unk = set(kw)-{"pose", "seat", "mood", "arms", "hold", "side", "face", "yaw", "look", "tilt", "roll", "scale", "glow", "idle"}; unk and s.err(f"unknown option '{sorted(unk)[0]}' for set")
    def mood(s, m): m in names("MOODS") or s.err(f"unknown mood '{m}' (one of {', '.join(sorted(names('MOODS')))})"); return m
    def armname(s, m): m in names("ARMS") or s.err(f"unknown arm pose '{m}' (one of {', '.join(sorted(names('ARMS')))})"); return m
    def prop(s, n): S = s.need(); n in S["props"] or s.err(f"no prop called '{n}' (declare it: prop {n} KIND at=x,y)"); return S["props"][n]
    def op_prop(s, x):
        s.flush(); S = s.need(); a = [w for w in x["args"] if w != "="]; kw = dict(x["kw"]); a or s.err("prop needs a name")
        n, kind = a[0], a[1] if len(a) > 1 else a[0]; ref = kind.startswith("file:")
        if ref: f = os.path.join(s.base, kind[5:]); os.path.isfile(f) or s.err(f"model file not found: {f}"); kind = "file:"+os.path.abspath(f)
        else: known_prop(kind) or s.err(f"unknown prop kind '{kind}'. Built in: {', '.join(sorted(prop_names()))}; or ph:<Poly Haven id>, file:<model.glb>")
        check_colours(s, kw); p = dict(kind=kind, pos=[0, 0, 0], yaw=s.num(kw.pop("yaw", 0)), tilt=s.num(kw.pop("tilt", 0)), roll=s.num(kw.pop("roll", 0)), scale=s.num(kw.pop("scale", 1)), hold=None, side="r")
        if "at" not in kw and len(a) > 2: kw["at"] = a[2]
        if "at" in kw: p["pos"] = s.pos(kw.pop("at"))
        if "z" in kw: p["pos"][2] = s.num(kw.pop("z"))
        if "hold" in kw: h = kw.pop("hold"); s.actor(h); p.update(hold=h, side=kw.pop("side", "r")); S["actors"][h]["arms"] = "hold" if p["side"] == "both" else "hold1"
        if kw.pop("hidden", None): p["hidden"] = True
        for k in ("alive", "quake", "spin"): k in kw and p.update({k: kw.pop(k)})
        p["kw"] = kw; S["props"][n] = p
    def op_extras(s, x):
        s.flush(); S = s.need(); kw = x["kw"]; n = int(s.num(x["args"][0] if x["args"] else 8)); b = [float(v) for v in kw["area"].split(",")] if "area" in kw else [v*.85 for v in sets.SETS[S["env"]]["bounds"]]; r = rng_of(S["id"], len(S["extras"]), n); pool = kw.get("who", "all"); C = [i for i, c in enumerate(castmod.CROWD) if pool == "all" or pool == "kids" and c[0] in ("girl", "boy") or pool == "adults" and c[0] not in ("girl", "boy")]
        if kw.get("seats"):
            Q = sets.SEATS.get(S["env"], {}); used = {tuple(a["pos"][:2]) for a in S["actors"].values()}; free = [q for q in Q.values() if (q[0], q[1]) not in used]; r.shuffle(free)
            for q in free[:n]: S["extras"].append(dict(c=r.choice(C), pos=[q[0], q[1], s.z(q[0], q[1])], yaw=q[2]+r.uniform(-6, 6), pose="sit", seat=q[3], arms=None)); 
            return
        P = [a["pos"][:2] for a in S["actors"].values()]+[e["pos"][:2] for e in S["extras"]]; gap = float(kw.get("gap", .75)); clear = float(kw.get("clear", 1.5)); na = len(S["actors"])
        for _ in range(n):
            for t in range(60):
                p = [r.uniform(b[0], b[2]), r.uniform(b[1], b[3])]
                if all(math.dist(p, q) > (clear if i < na else gap) for i, q in enumerate(P)) and not _blocked(S["env"], *p): break
            else: continue
            P.append(p); y = s.facing(kw["face"], [*p, 0])+r.uniform(-15, 15) if "face" in kw else r.choice([r.uniform(-180, 180), 0, 180, 90, -90]); S["extras"].append(dict(c=r.choice(C), pos=[*p, s.z(*p)], yaw=y, pose=kw.get("pose", "stand"), arms=r.choice([None, None, "crossed", "clasp", "hips", "talk", "pockets", "hold1"]) if not kw.get("arms") else kw["arms"], mood=r.choice(["neutral", "smile", "happy"])))
    def op_light(s, x):
        ok = {"key", "fill", "rim", "side", "color", "rimcolor", "level", "exposure", "dim", "lights"}; bad = set(x["kw"])-ok; bad and s.err(f"unknown light option '{sorted(bad)[0]}' (use {', '.join(sorted(ok))})"); check_colours(s, x["kw"]); (s.cur["light"] if s.cur else s.need()["light"]).update(x["kw"]); 
        if s.cur: s.scene["light"].update(x["kw"])

    # ------------------------------------------------ shots
    def flush(s):
        """statements that dress the set belong between shots"""
        if s.cur: s.close()
    def op_shot(s, x):
        s.close(); S = s.need(); a = x["args"]; kw = dict(x["kw"]); a or s.err("shot needs a size: wide full ms mcu cu ecu two ots pov insert group top"); kind = a[0]; on = [w for w in a[1:] if w not in ("on", "and", "+", "of", "over")]; on = [p for w in on for p in w.split(",") if p] if not any(re.match(r"^-?[\d.]", w) for w in on) else on
        for A in list(S["actors"].values()):
            w = A.pop("later", None)
            if w: s.actor(w); A["yaw"] = s.facing(w, A["pos"]); A["look"] = w
        kinds = {"ecu", "cu", "mcu", "ms", "mls", "full", "wide", "xwide", "two", "ots", "group", "insert", "pov", "top", "closeup", "close", "medium", "mid", "master", "establish", "twoshot", "over", "detail", "long", "cowboy", "static"}; kind in kinds or s.err(f"unknown shot size '{kind}' (use {', '.join(sorted(kinds))})")
        for i, w in enumerate(on):
            if w in s.cast: s.actor(w)
            elif w not in S["props"]: s.pos(w)
        ok = {"lens", "move", "amount", "f", "side", "angle", "height", "size", "tilt", "roll", "follow", "at", "look", "dof", "dur", "grade", "tail", "hide", "head"}; bad = set(kw)-ok; bad and s.err(f"unknown shot option '{sorted(bad)[0]}' (use {', '.join(sorted(ok))})")
        cam = dict(kind="wide" if kind == "static" else kind, on=on, **{k: v for k, v in kw.items() if k in ok-{"dur", "grade", "tail", "at", "look", "hide", "head"}})
        if "at" in kw: cam["at"] = s.pos(kw["at"]); len(kw["at"].split(",")) < 3 and cam["at"].__setitem__(2, cam["at"][2]+1.5)
        if "look" in kw: t = s.tgt(kw["look"]); cam["look"] = t
        s.cur = dict(cam=cam, dur=s.num(kw["dur"]) if "dur" in kw else None, tail=s.num(kw.get("tail", .4)), t=s.num(kw.get("head", .25)), end=0, start=dict(actors=copy.deepcopy(S["actors"]), props=copy.deepcopy(S["props"])), acts={n: [] for n in S["actors"]}, pacts={n: [] for n in S["props"]}, fx=[], audio=[], subs=[], titles=[], fades=[], light=dict(S["light"]), grade=kw.get("grade", S["look"]), hide=set(kw.get("hide", "").split(",")) - {""}, looked=set(), say=0, line=x["line"], src=x["src"])
    op_cut = op_shot
    def c(s): s.cur or s.err("no shot is open. Start one: shot ms maya"); return s.cur
    def when(s, x):
        c = s.c(); a = x.get("at")
        if a is None: return c["t"]
        return c["t"]+float(a) if a.startswith("+") else float(a)
    def done(s, x, t1):
        c = s.cur; c["end"] = max(c["end"], t1)
        if x.get("block"): c["t"] = max(c["t"], t1)
    def op_wait(s, x): c = s.c(); c["t"] += s.num(x["args"][0] if x["args"] else 1, "wait"); c["end"] = max(c["end"], c["t"])
    op_hold = op_wait
    def act(s, who, **a): s.cur["acts"].setdefault(who, []).append(a); return a
    def op_say(s, x):
        c = s.c(); n, txt = x["args"]; S = s.scene; tags = x["tags"]; vo = any(t in tags for t in ("vo", "v.o.", "o.s.", "os", "off")); vo or s.actor(n) and n in c["start"]["actors"] or vo or s.err(f"{n} is not on set in this shot (use `set {n} ...` before the shot, or tag the line (vo))")
        r = voice.synth(**x["req"]) if s.tts else voice.estimate(txt, x["req"]["speed"], x["req"]["tags"]); t = s.when(x); gap = float(x["kw"].get("gap", .18 if c["say"] else .1)); 
        if x["at"] is None: t = t-.35 if "overlap" in tags else t+gap
        t = max(0, t); bad = [g for g in tags if g not in names("MOODS") and g not in TAGS]; bad and s.err(f"unknown tag '{bad[0]}' (moods, or {', '.join(sorted(TAGS))})"); emo = next((g for g in tags if g in names("MOODS")), None); c["say"] += 1; c["audio"].append(dict(k="say", t=round(t, 3), req=x["req"], vo=vo, who=n, dur=r["dur"])); c["subs"].append((t, t+r["dur"], n, txt))
        if not vo:
            s.act(n, k="say", t0=round(t, 3), dur=round(r["dur"], 3), vis=r["vis"], env=[round(float(e), 3) for e in r["env"]], emo=emo or S["actors"][n]["mood"])
            if emo: s.act(n, k="mood", name=emo, t0=max(0, t-.2)); S["actors"][n]["mood"] = emo
            O = [m for m in S["actors"] if m != n]; to = x["kw"].get("to")
            if to: s.look(n, s.tgt(to), max(0, t-.15))
            elif O and n not in c["looked"]:
                near = min(O, key=lambda m: math.dist(S["actors"][m]["pos"], S["actors"][n]["pos"])); prev = c.get("last"); prev = prev if prev in O else near
                if S["actors"][n].get("look") != prev: s.look(n, prev, max(0, t-.15), auto=True)
            for m in O:
                if m not in c["looked"] and S["actors"][m]["pose"] not in ("sleep",) and S["actors"][m].get("look") != n: s.look(m, n, t+.12+.09*(len(m) % 3), auto=True)
            c["last"] = n
        end = t+r["dur"]; c["end"] = max(c["end"], end); c["t"] = end if x["at"] is None else max(c["t"], end if x["block"] else c["t"])
    def look(s, n, to, t, auto=False, dur=None):
        a = s.act(n, k="look", to=to, t0=round(t, 3)); dur and a.update(dur=dur); s.scene["actors"][n]["look"] = to
        if not auto: s.cur["looked"].add(n)
    def op_do(s, x):
        a = x["args"]; who = a[0]; S = s.need()
        if who in S["props"]: return s.prop_do(x)
        for n in who.split(","):
            if n not in s.cast: s.err(f"'{n}' is neither a cast member nor a prop. Cast: {', '.join(s.cast) or 'empty'}")
        c = s.c(); t = s.when(x); kw = dict(x["kw"]); block = x["block"]
        for n in who.split(","): s.verb(x, n, [w for w in a[1:]], kw, t)
    def verb(s, x, n, w, kw, t):
        c = s.cur; S = s.scene; A = s.actor(n)
        if n not in c["start"]["actors"]: c["start"]["actors"][n] = copy.deepcopy(A)
        v = re.sub(r"^(\w+?)(es|s)$", lambda m: m[1] if m[1] in ALLV else m[1]+"e" if m[1]+"e" in ALLV else m[0], w[0]) if w[0] not in ALLV else w[0]; r = [q for q in w[1:] if q not in PEOPLE_VERBS]; d = s.num(kw["dur"], "dur") if "dur" in kw else None; M = names("MOODS")
        if v == "feel": v = r[0] if r else "neutral"; r = r[1:]
        if v in WALK:
            r or s.err(f"where should {n} {v} to? e.g. `{n} {v} door`"); st = {"stroll": "slow", "jog": "run"}.get(v, v); P = [A["pos"]]
            for q in r:
                p = s.pos(q, who=n)
                if q in S["actors"] or q in S["props"]:      # stop at arm's length
                    k = float(kw.get("gap", .85 if q in S["actors"] else .55)); o = P[-1]; L = math.dist(o[:2], p[:2]); f = max(0, (L-k)/max(L, 1e-6)); p = [o[0]+(p[0]-o[0])*f, o[1]+(p[1]-o[1])*f, 0]; p[2] = s.z(p[0], p[1])
                P.append(p)
            D = sum(math.dist(a[:2], b[:2]) for a, b in zip(P, P[1:]))
            if D < .05: return
            H = _height(s.cast[n]["rec"]); sp = SPEED[v]*H*float(kw.get("speed", 1)); thr = "through" in kw or kw.get("ease") == "0"; T = d or D/sp+(0 if thr else .45); P = _drape(P, s.z); stand = A["pose"] != "stand"
            if stand: s.act(n, k="pose", name="stand", t0=t, t1=t+.7, pos=_ahead(A)); P[0] = _ahead(A); t += .6
            s.act(n, k="walk", pts=P, t0=round(t, 3), t1=round(t+T, 3), style=st, ease=[0, 0] if kw.get("through") in ("both", "1", "yes") else [0, 1] if kw.get("through") == "in" else [1, 0] if kw.get("through") == "out" else [1, 1]); A.update(pos=P[-1], yaw=s.yaw_to(P[-2], P[-1]), pose="stand")
            if n not in c["looked"] and A.get("look") != "front" and D > 1.2: s.act(n, k="look", to="front", t0=round(t, 3)); A["look"] = "front"
            c["audio"].append(dict(k="steps", t=t, dur=T, n=max(1, round(D/(H*(.62 if st == "run" else .41)))), style=st, env=S["env"], who=n)); e = t+T
            if "face" in kw: y = s.facing(kw["face"], A["pos"]); s.act(n, k="turn", yaw=y, t0=e, t1=e+.5); A["yaw"] = y; e += .5
            s.done(x, e)
        elif v in ("face", "turn"):
            q = r[0] if r else s.err("face whom?"); y = s.facing({"around": str(A["yaw"]+180)}.get(q, q), A["pos"]); dy = abs((y-A["yaw"]+180) % 360-180); T = d or .35+dy/240; s.act(n, k="turn", yaw=y, t0=t, t1=t+T); A["yaw"] = y; q in S["actors"] and s.look(n, q, t, auto=True); s.done(x, t+T)
        elif v in ("look", "glance"):
            q = r[0] if r else "front"; o = A["look"]; s.look(n, s.tgt(q), t)
            if v == "glance": s.look(n, o, t+(d or .9))
            s.done(x, t+(d or .5))
        elif v in POSES or v in ("rise", "fall"):
            v = {"rise": "stand", "fall": "fallen"}.get(v, v); T = d or POSES[v]; q = dict(k="pose", name=v, t0=t, t1=t+T); e = S["env"]; seat = sets.SEATS.get(e, {}).get(r[0]) if r else None
            if seat and v in ("sit", "slouch"): q.update(seat=seat[3], pos=s.pos(r[0]), yaw=seat[2]); A.update(seat=seat[3], pos=q["pos"], yaw=seat[2])
            elif r and r[0] == "bed" and e in sets.BEDS and v in ("lie", "sleep", "situp"): b = sets.BEDS[e]; q.update(seat=b[3], pos=[b[0], b[1], 0], yaw=b[2]); A.update(seat=b[3], pos=q["pos"], yaw=b[2])
            elif v in ("sit", "slouch", "lie", "situp"): q["seat"] = A["seat"] = s.num(kw.get("seat", A["seat"] if A["pose"] in ("lie", "sleep", "situp") else 0 if v == "lie" else .45))
            elif v == "stand" and A["pose"] in ("sit", "slouch"): q["pos"] = _ahead(A); A["pos"] = q["pos"]
            if v == "fallen": c["audio"].append(dict(k="sfx", name="thud", t=t+T*.8, vol=.7))
            s.act(n, **q); A["pose"] = v; s.done(x, t+T)
        elif v in HITS: T = d or HITS[v]; s.act(n, k="hit", name=v, t0=t, dur=T, amt=float(kw.get("amount", 1)), n=float(kw.get("n", 2))); s.done(x, t+T)
        elif v == "relax": s.act(n, k="arms", name="relax", t0=t, side="both"); A["arms"] = None; s.done(x, t+.5)
        elif v in ("reach", "touch", "grab", "use", "work") and r:
            q = dict(k="arms", name="reach", t0=t, to=s.tgt(r[0]), side=kw.get("hand", {"use": "both", "work": "both"}.get(v, "r"))); 
            if d: q["t1"] = t+d
            if v in ("grab",): q["curl"] = .8
            if kw.get("held") in ("yes", "1", "true"): q["t0"] = t-3      # already touching when the shot begins, so cuts match
            s.act(n, **q); r[0] in S["props"] and n not in c["looked"] and s.look(n, r[0], q["t0"], auto=True); s.done(x, t+(d or .6))
        elif v in ("take", "pick", "hold", "catch"):
            r or s.err(f"{v} what?"); p = s.prop(r[-1] if v == "pick" else r[0]); pn = r[-1] if v == "pick" else r[0]; sd = kw.get("hand", "r"); T = d or .6; now = v == "hold" or p.get("hold")
            if not now: s.act(n, k="arms", name="reach", to=pn, t0=t, t1=t+T, side=sd, curl=.4, out=.35); n in c["looked"] or s.look(n, pn, t, auto=True)
            t1 = t if now else t+T; nm = kw.get("pose", "hold" if sd == "both" else "hold1"); s.act(n, k="arms", name=s.armname(nm), t0=t1-(0 if now else .05), side=sd, **{"in": .5}); c["pacts"].setdefault(pn, []).append(dict(k="hold", t0=t1, actor=n, side=sd)); p.update(hold=n, side=sd); A["arms"] = nm; s.done(x, t1+.4)
        elif v == "give":
            len(r) > 1 or s.err("give what to whom? e.g. `maya give stone to theo`"); pn, m = r[0], r[1]; p = s.prop(pn); B = s.actor(m); T = d or .7; mid = [(A["pos"][i]+B["pos"][i])/2 for i in range(3)]; mid[2] += .62*_height(s.cast[n]["rec"]); s.act(n, k="arms", name="reach", to=mid, t0=t, t1=t+T+.15, side="r", curl=.6); s.act(m, k="arms", name="reach", to=mid, t0=t+.15, t1=t+T+.2, side="r", curl=.5); s.act(m, k="arms", name="hold1", t0=t+T+.1, side="r"); s.act(n, k="arms", name="relax", t0=t+T+.2, side="both"); c["pacts"].setdefault(pn, []).append(dict(k="hold", t0=t+T, actor=m, side="r")); p.update(hold=m, side="r"); A["arms"] = None; B["arms"] = "hold1"; s.done(x, t+T+.4)
        elif v in ("put", "place", "drop", "throw"):
            r or s.err(f"{v} what?"); pn = r[0]; p = s.prop(pn); T = d or .7
            if v in ("put", "place"): to = s.pos(r[1]) if len(r) > 1 else s.err("put it where?"); s.act(n, k="arms", name="reach", to=to, t0=t, t1=t+T+.1, side="r", curl=.6, dz=.05); c["pacts"].setdefault(pn, []).append(dict(k="move", t0=t+.15, t1=t+T, to=to, yaw=float(kw.get("yaw", 0)))); p.update(hold=None, pos=to)
            else:
                vel = [0, 0, 0]
                if v == "throw":
                    q = s.pos(r[1]) if len(r) > 1 else [A["pos"][0]+3*math.sin(math.radians(A["yaw"])), A["pos"][1]-3*math.cos(math.radians(A["yaw"])), 0]; fl = float(kw.get("flight", .8)); vel = [(q[0]-A["pos"][0])/fl, (q[1]-A["pos"][1])/fl, (q[2]-A["pos"][2]-1.0)/fl+4.9*fl]; s.act(n, k="arms", name="raise", t0=t, t1=t+.45, side="r", **{"in": .3}); t += .4
                c["pacts"].setdefault(pn, []).append(dict(k="drop", t0=t, vel=vel)); p.update(hold=None); p["pos"] = [A["pos"][0]+.35*math.sin(math.radians(A["yaw"])), A["pos"][1]-.35*math.cos(math.radians(A["yaw"])), A["pos"][2]]; c["audio"].append(dict(k="sfx", name="clatter", t=t+.42, vol=.6))
            s.act(n, k="arms", name="relax", t0=t+T+.1, side="both"); A["arms"] = None; s.done(x, t+T+.3)
        elif v in ("push", "shove") and r: m = r[0]; B = s.actor(m); s.act(n, k="arms", name="push", t0=t, t1=t+.7, side="both"); s.act(m, k="hit", name="shove", t0=t+.32, dur=.9, amt=float(kw.get("amount", 1))); c["audio"].append(dict(k="sfx", name="cloth", t=t+.3, vol=.7)); s.done(x, t+1.1)
        elif v in ("highfive", "fistbump", "handshake", "hug"):
            r or s.err(f"{v} whom?"); m = r[0]; B = s.actor(m); T = d or dict(highfive=.9, fistbump=1.0, handshake=1.8, hug=2.6)[v]
            if v == "hug":
                for q in (n, m): s.act(q, k="arms", name="hug", t0=t, t1=t+T, side="both")
            else:
                mid = [(A["pos"][i]+B["pos"][i])/2 for i in range(3)]; mid[2] += dict(highfive=.88, fistbump=.64, handshake=.56)[v]*_height(s.cast[n]["rec"])
                for q in (n, m): s.act(q, k="arms", name="reach", to=mid, t0=t, t1=t+T, side="r", curl=dict(highfive=.05, fistbump=1, handshake=.5)[v])
                v != "handshake" and c["audio"].append(dict(k="sfx", name="clap1" if v == "highfive" else "tap", t=t+.42, vol=.8))
            s.done(x, t+T)
        elif v in ("exit", "leave"): q = r[0] if r else ("left" if A["pos"][0] < 0 else "right"); p = s.pos(q); s.verb(dict(x, block=x["block"]), n, ["walk", f"{p[0]},{p[1]}"], {**kw, "through": "out"}, t)
        elif v in names("ARMS") and v != "hang":
            side = kw.get("hand", "both" if v in ("hips", "crossed", "behind", "clasp", "pockets", "present", "shrug", "clap", "hold", "work", "cheer", "shield", "hug", "push", "desk", "knees", "lap", "fold", "talk") else "r"); q = dict(k="arms", name=v, t0=t, side=side); T = d or SHORT.get(v)
            if r: q["to"] = s.tgt(r[0]); v in ("point", "pointat") and n not in c["looked"] and s.look(n, q["to"], t, auto=True)
            if T: q["t1"] = t+T
            else: A["arms"] = v
            s.act(n, **q); v in ("clap",) and c["audio"].append(dict(k="sfx", name="claps", t=t, vol=.5)); s.done(x, t+(T or .5))
        elif v in M: s.act(n, k="mood", name=v, t0=t, w=float(kw.get("amount", 1)), **{"in": float(kw.get("in", .4))}); A["mood"] = v; s.done(x, t+.4)
        else: s.err(f"{n} doesn't know how to '{w[0]}'. Moves: {', '.join(sorted(ALLV-M))}. Moods: {', '.join(sorted(M))}")
    def prop_do(s, x):
        c = s.c(); a = x["args"]; pn = a[0]; p = s.prop(pn); v = a[1]; r = [q for q in a[2:] if q not in PEOPLE_VERBS]; kw = x["kw"]; t = s.when(x); d = float(kw.get("dur", .8)); L = c["pacts"].setdefault(pn, [])
        if v == "move": to = s.pos(r[0]) if r else s.err("move where?"); q = dict(k="move", t0=t, t1=t+d, to=to, arc=float(kw.get("arc", 0)), yaw=float(kw.get("yaw", p["yaw"])), tilt=float(kw.get("tilt", 0)), roll=float(kw.get("roll", 0))); p.update(pos=to, yaw=q["yaw"], tilt=q["tilt"], roll=q["roll"], hold=None)
        elif v == "glow": q = dict(k="glow", t0=t, t1=t+d, v=s.num(r[0] if r else 1)); p["kw"] = {**p["kw"], "glow": q["v"]}
        elif v in ("hide", "show"): q = dict(k=v, t0=t); p["hidden"] = v == "hide"; d = 0
        elif v in ("drop", "throw"): q = dict(k="drop", t0=t, vel=[float(z) for z in kw.get("vel", "0,0,0").split(",")]); p["hold"] = None; p["pos"][2] = s.z(*p["pos"][:2]); c["audio"].append(dict(k="sfx", name="clatter", t=t+.4, vol=.6))
        elif v == "pull": q = dict(k="pull", t0=t, t1=t+d); c["audio"].append(dict(k="sfx", name="lever", t=t, vol=.8))
        else: s.err(f"props can move, glow, hide, show, drop, pull (got '{v}')")
        L.append(q); s.done(x, t+d)
    def op_move(s, x): x["args"] = [x["args"][0], "move"]+x["args"][1:]; s.prop_do(x)
    def op_fx(s, x):
        c = s.c(); a = x["args"]; a or s.err("fx needs a kind"); kw = dict(x["kw"]); k = a[0]; k in FXK or s.err(f"unknown fx '{k}' (one of {', '.join(sorted(FXK))})"); t = s.when(x); d = s.num(kw.pop("dur"), "dur") if "dur" in kw else {"explosion": 3.5, "impact": 3.5, "sparks": 1.2, "eruption": 4, "flash": .5, "shake": .8, "meteor": 1.6}.get(k)
        if k in ("flash", "whiteout", "white", "black"): c["fades"].append((k, t, d or .8, kw.get("color", "white" if k != "black" else "black"))); s.done(x, t+(d or .8)); return
        at = kw.pop("at", a[1] if len(a) > 1 else None); q = dict(kind=k, t0=t, dur=d, kw=kw)
        if at is not None: p = s.tgt(at) if at in s.scene["props"] or at in s.scene["actors"] else s.pos(at); q["at"] = p
        if "from" in kw: kw["from_"] = [float(z) for z in kw.pop("from").split(",")]
        c["fx"].append(q); au = {"explosion": "boom", "impact": "boom", "sparks": "zap", "eruption": "splat", "meteor": "roar", "rain": "rain", "fire": "fire", "lightning": "thunder", "magic": "shimmer"}.get(k)
        if au and kw.get("sound") != "0": c["audio"].append(dict(k="sfx", name=au, t=t, vol=float(kw.get("vol", 1)), dur=d))
        d and s.done(x, t+min(d, 60))
    def op_sfx(s, x):
        from .audio import SFX
        a = x["args"]; a or s.err("sfx needs a name"); c = s.c(); f = a[0]; t = s.when(x)
        if f not in SFX: p = os.path.join(s.base, f); os.path.isfile(p) or s.err(f"unknown sound '{f}' (a file, or one of {', '.join(sorted(SFX))})"); f = os.path.abspath(p)
        c["audio"].append(dict(k="sfx", name=f, t=t, vol=float(x["kw"].get("vol", 1)), dur=float(x["kw"]["dur"]) if "dur" in x["kw"] else None))
    def op_music(s, x):
        from .audio import MUSIC
        a = x["args"]; a or s.err("music needs a mood, a file, or stop"); f = a[0]
        if f not in ("stop", "off") and f not in MUSIC: p = os.path.join(s.base, f); os.path.isfile(p) or s.err(f"unknown music '{f}' (a file, or one of {', '.join(sorted(MUSIC))})"); f = os.path.abspath(p)
        q = dict(k="music", name=f, vol=float(x["kw"].get("vol", 1)), t=s.when(x) if s.cur else 0, fade=float(x["kw"].get("fade", 2))); s.cur["audio"].append(q) if s.cur else s.pending.append(q)
    def op_amb(s, x): 
        from .audio import AMB
        n = x["args"][0]; n in AMB or n in ("off", "none") or s.err(f"unknown ambience '{n}' (one of {', '.join(sorted(AMB))})"); s.need()["amb"] = None if n in ("off", "none") else n
    def op_title(s, x):
        c = s.c(); a = x["args"]; txt = " ".join(a) or s.err("title needs text"); t = s.when(x); st = x["kw"].get("style", "super"); st in ("super", "card", "lower", "big", "credits") or s.err("title style: super, card, lower, big, credits"); d = float(x["kw"].get("dur", 3)); c["titles"].append(dict(text=txt.replace("|", "\n"), t0=t, dur=d, style=st, color=x["kw"].get("color"))); s.done(x, t+d)
    op_sub = op_title
    def op_fade(s, x): c = s.c(); a = x["args"]; w = a[0] if a else "in"; d = s.num(x["kw"].get("dur", a[1] if len(a) > 1 and re.match(r"^[\d.]+$", a[1]) else 1)); col = x["kw"].get("color", next((q for q in a[1:] if q in ("white", "black")), "black")); w in ("in", "out") or s.err("fade in|out [white|black] [seconds]"); c["fin" if w == "in" else "fout"] = (col, d); c["end"] = max(c["end"], c["t"]+(d if w == "out" else 0))

    def close(s):
        c = s.cur
        if not c: return
        S = s.scene; s.cur = None; fps = s.o.get("fps") or s.movie["fps"]; d = c["dur"] if c["dur"] else max(c["end"]+c["tail"], c["t"]+c["tail"] if c["say"] or c["t"] > .3 else 0, 1.2 if c["end"] else 3.0)
        n = max(2, round(d*fps)); d = n/fps; on = set(c["cam"]["on"]); A = {}
        for m, st in c["start"]["actors"].items():
            if m in c["hide"]: continue
            acts = c["acts"].get(m, []); start = dict(pos=st["pos"], yaw=st["yaw"], pose=st["pose"], seat=st["seat"], look=st["look"], mood=st["mood"], **({"idle": st["idle"]} if "idle" in st else {}))
            if st.get("arms"): acts = [dict(k="arms", name=st["arms"], t0=-5, side="both" if st["arms"] not in ("hold1", "think", "phone", "raise") else "r")]+acts
            A[m] = dict(rec=s.cast[m]["rec"], start=start, acts=acts)
        P = {}
        for m, st in c["start"]["props"].items():
            if m in c["hide"]: continue
            start = {k: st[k] for k in ("pos", "yaw", "tilt", "roll", "scale")}; st.get("hold") and start.update(hold=st["hold"], side=st.get("side", "r")); st.get("hidden") and start.update(hidden=True); P[m] = dict(kind=st["kind"], kw=st["kw"], start=start, acts=c["pacts"].get(m, []), **{k: st[k] for k in ("alive", "quake", "spin") if k in st})
        for m, st in S["props"].items():       # dropped things stay where they fell only within the shot; keep the floor position afterwards
            pass
        X = [dict(rec=castmod.recipe(*castmod.CROWD[e["c"]])[0], **{k: v for k, v in e.items() if k != "c"}) for e in S["extras"]]; spec = dict(set=dict(env=S["env"], tod=S["tod"], kw=S["kw"]), dur=round(d, 4), n=n, fps=fps, actors=A, props=P, extras=X, cam=c["cam"], fx=c["fx"], light=c["light"])
        post = dict(titles=c["titles"], fades=c["fades"], fin=c.get("fin"), fout=c.get("fout"), look=c["grade"] or ""); idx = len(s.shots)+1; c["audio"] = s.pending+c["audio"]; s.pending = []
        s.shots.append(dict(id=f"{idx:04d}", scene=S["id"], slug=S["slug"], spec=spec, post=post, audio=c["audio"], subs=c["subs"], amb=S["amb"], verb=S["verb"], env=S["env"], line=c["line"], src=c["src"]))
        for A_ in S["actors"].values(): A_["pos"] = [round(v, 4) for v in A_["pos"]]

TAGS = {"vo", "v.o.", "o.s.", "os", "off", "overlap", "phone", "radio", "megaphone", *voice.FAST, *voice.GAIN}
FXK = {"sparks", "smoke", "steam", "dust", "fog", "motes", "fireflies", "rain", "snow", "confetti", "fire", "embers", "eruption", "foam", "explosion", "impact", "meteor", "glow", "lightning", "flicker", "shake", "magic", "godrays", "flash", "white", "whiteout", "black"}
VERBS = {"face", "turn", "look", "glance", "rise", "fall", "relax", "reach", "touch", "grab", "use", "take", "pick", "hold", "catch", "give", "put", "place", "drop", "throw", "push", "shove", "highfive", "fistbump", "handshake", "hug", "exit", "leave", "feel"}
ALLV = VERBS | set(WALK) | set(POSES) | set(HITS) | names("ARMS")-{"hang"} | names("MOODS")

def _height(r): a = float(r.get("age", 30)); return 1.72 if a >= 17 else 1.0+.045*a if a < 10 else 1.32+(a-10)*.05
def _ahead(A): y = math.radians(A["yaw"]); return [A["pos"][0]+.42*math.sin(y), A["pos"][1]-.42*math.cos(y), A["pos"][2]]
def _drape(P, z):
    flat = all(abs(z(p[0]+(q[0]-p[0])*k/8, p[1]+(q[1]-p[1])*k/8)-p[2]) < .004 for p, q in zip(P, P[1:]) for k in range(9)); 
    if flat: return P
    out = [P[0]]
    for p, q in zip(P, P[1:]):
        n = max(1, int(math.dist(p[:2], q[:2])/.3))
        for k in range(1, n+1): x, y = p[0]+(q[0]-p[0])*k/n, p[1]+(q[1]-p[1])*k/n; out.append([x, y, z(x, y)])
    return out
def _blocked(env, x, y): return env == "gym" and (1.4 < y < 2.6 or 4.3 < y < 5.5) and abs(x) < 8 or env == "clearing" and math.hypot(x, y) < 1.9
@functools.lru_cache
def prop_names():
    t = ast.parse((HERE/"blender"/"props.py").read_text(encoding="utf-8")); o = set()
    for n in t.body:
        if isinstance(n, ast.FunctionDef) and [a.arg for a in n.args.args] == ["p", "k"]: o.add(n.name)
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("PH", "ALIAS"): o |= {k.arg for k in n.value.keywords}
    return o-{"tableprop"} | {"foldingtable"}
def known_prop(k): return k in prop_names() or k.startswith("ph:")

def _one(r): 
    voice.synth(**r); return 0
def _warm(reqs):
    """download the voices and synthesise uncached lines in parallel processes"""
    if not reqs: return
    from . import dl; dl.voice(*sorted({v for r in reqs for v in voice.names(r["voice"])}))
    todo = [r for r in {json.dumps(r, sort_keys=True): r for r in reqs}.values() if not voice.cached(**r)]
    if not todo: return
    n = min(3, max(1, (os.cpu_count() or 2)//2), 1+len(todo)//12); print(f"  speaking {len(todo)} lines", flush=True)
    if n == 1: [_one(r) for r in todo]; return
    import concurrent.futures as cf, multiprocessing as mp
    with cf.ProcessPoolExecutor(n, mp_context=mp.get_context("spawn")) as ex: list(ex.map(_one, todo, chunksize=4))

def plan(text, src="scene code", base=".", opts=None, tts=True): return Planner(parse(text, src, base), base, opts, tts).run()
