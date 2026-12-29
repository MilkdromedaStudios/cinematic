"""Fountain screenplay -> scene code: a rough cut with blocking, coverage, moods, sounds and titles.
Edit the results freely; `cast.cine` is kept when it already exists."""
import pathlib, re
from . import plan, sets
from .lang import KEYWORDS
SETMAP = [("behind the bleachers", "bleachers"), ("under the bleachers", "bleachers"), ("bathroom", "bathroom"), ("restroom", "bathroom"), ("gym", "gym"), ("classroom", "classroom"), ("hallway", "hallway"), ("corridor", "hallway"), ("library", "library"), ("courtyard", "fence"), ("fence", "fence"), ("clearing", "clearing"), ("crater", "clearing"), ("woods", "woods"), ("forest", "woods"), ("kitchen", "kitchen"), ("dining", "kitchen"), ("garage", "garage"), ("roof", "roof"), ("back room", "workshop"), ("workshop", "workshop"), ("workroom", "workshop"), ("lab", "workshop"), ("room", "bedroom_m"), ("bedroom", "bedroom_m"), ("apartment", "bedroom_t"), ("diner", "diner"), ("cafe", "diner"), ("restaurant", "diner"), ("stage", "stage"), ("auditorium", "stage"), ("theater", "stage"), ("field", "field"), ("farm", "field"), ("highway", "highway"), ("road", "highway"), ("park", "park"), ("street", "street"), ("town", "street"), ("shop", "shop"), ("store", "shop"), ("school", "school"), ("house", "house"), ("home", "house"), ("space", "space")]
DEFAULT_IN, DEFAULT_OUT = "studio", "park"
# where a conversation of 1..6 people reads well in each set
SPOT = dict(gym=(0, -.6), bleachers=(0, 0), classroom=(0, -2.6), hallway=(0, .2), bathroom=(0, .1), library=(1.6, -.4), kitchen=(.75, .4), bedroom_m=(.35, -.1), bedroom_t=(.55, -.2), shop=(.1, -.3), workshop=(0, .15), garage=(0, -.2), diner=(0, -.6), stage=(0, .3), school=(0, 0), fence=(0, .1), woods=(0, -.1), clearing=(0, -2.1), street=(0, .5), house=(0, .5), roof=(0, .55), field=(0, 0), highway=(-6, 5.2), park=(0, .2), studio=(0, 0), space=(0, 0))
MOOD = [("whisper", "whisper"), ("quiet", "quiet"), ("low", "quiet"), ("soft", "tender"), ("gentl", "tender"), ("shout", "shout"), ("yell", "shout"), ("calling", "shout"), ("megaphone", "megaphone"), ("angr", "angry"), ("furious", "angry"), ("sad", "sad"), ("cry", "cry"), ("tear", "cry"), ("laugh", "laugh"), ("grin", "smile"), ("smil", "smile"), ("deadpan", "deadpan"), ("flat", "deadpan"), ("dry", "dry"), ("nervous", "nervous"), ("scared", "scared"), ("afraid", "scared"), ("panic", "scared"), ("excited", "excited"), ("bright", "excited"), ("surprised", "surprised"), ("confused", "confused"), ("tired", "tired"), ("sleep", "tired"), ("pillow", "tired"), ("sarcas", "sarcastic"), ("proud", "proud"), ("small", "sad"), ("to herself", "quiet"), ("to himself", "quiet"), ("into phone", "neutral"), ("radio", "radio"), ("phone", "neutral")]
VERB = [(r"nods", "nod"), (r"shakes (?:her|his|their) head", "shake"), (r"laughs|cracks up|giggles", "laugh"), (r"grins|smiles|beams", "smile"), (r"shrugs", "shrug"), (r"sighs|exhales", "sigh"), (r"glares|scowls|fumes", "angry"), (r"frowns|squints", "confused"), (r"flinches|winces|jumps back", "flinch"), (r"gasps", "gasp"), (r"covers (?:her|his|their) (?:face|eyes)", "facepalm"), (r"crosses (?:her|his|their) arms|folds (?:her|his|their) arms", "crossed"), (r"kneels|crouches|squats", "kneel2"), (r"(?:slides|sinks|sits|drops) (?:down )?(?:on|to|onto) the (?:floor|ground|grass)", "floor"), (r"stands up|gets up|scrambles? up|gets to (?:her|his|their) feet|stands$", "stand"), (r"waves", "wave"), (r"claps|applauds", "clap"), (r"jumps|leaps|hops", "jump"), (r"stumbles|trips", "stumble"), (r"cries|sobs|weeps|eyes fill|starts to cry", "cry"), (r"looks (?:up|at the sky|at the ceiling)", "look up"), (r"looks down|at (?:her|his|their) (?:shoes|feet)", "look down"), (r"looks away|turns away", "look away"), (r"stares|freezes|stops", "surprised"), (r"scratches", "scratch"), (r"cheers|pumps (?:a|her|his|their) fist|throws up (?:her|his|their) (?:arms|hands)", "cheer"), (r"points", "point"), (r"rubs (?:her|his|their) eyes|yawns", "tired"), (r"thinks|considers", "think")]
MOVE = [(r"(?:runs|sprints|bolts|races|dashes) (?:out|off|away)|takes off", "exit", "run"), (r"(?:walks|storms|heads|goes) (?:out|off|away)|leaves\b|exits|is gone", "exit", "walk"), (r"(?:walks|crosses|comes|steps|moves|goes) (?:over )?(?:to|toward|towards|up to)", "to", "walk"), (r"(?:runs|rushes|races|sprints|hurries) (?:over )?(?:to|toward|towards|up to|after)", "to", "run")]
SOUND = [(r"click", "click"), (r"boom|explo", "boom"), (r"clatter|crash", "clatter"), (r"thud|thump|whump", "thud"), (r"beep", "beep"), (r"smoke alarm|alarm|shriek", "alarm"), (r"bell|rings\b|ringing", "bell"), (r"buzz", "buzzer"), (r"hum\b|hums|humming", "hum"), (r"snap|crack", "tap"), (r"screech|creak", "creak"), (r"chime|gong|clocks? (?:go|goes) off", "chime"), (r"jingle", "ding"), (r"applau", "applause"), (r"thunder", "thunder"), (r"shatter|broken glass", "glass"), (r"splash|gurgle", "water"), (r"slam|door (?:opens|closes|shuts)", "door"), (r"roar", "roar"), (r"spark", "zap"), (r"tick(?:s|ing)\b", "ticks"), (r"heartbeat|pulse", "heartbeat"), (r"flash(?:es)? white|^white\.?$", "reset")]
TRANS = re.compile(r"^(?:.*\bTO:|FADE (?:IN|OUT)[.:]?|CUT TO BLACK\.?|THE END\.?|END MONTAGE\.?|MONTAGE.*|BLACK\.?|WHITE\.?|LATER\.?|INTERCUT.*)$")

def ident(n):
    n = re.sub(r"[^a-z0-9]+", "_", n.lower().replace("'", "")).strip("_"); n = re.sub(r"^(ms|mr|mrs|dr|principal)_(?=.)", "", n); return n+"_" if n in KEYWORDS else n
def parse(text):
    """-> title, scenes: [dict(head, items=[('action', text) | ('say', cue, extension, parenthetical, text) | ('title', text) | ('trans', text)])]"""
    L = text.replace("\r", "").replace("\t", "    ").split("\n"); title = "Untitled"; i = 0
    if L and re.match(r"^\s*[A-Za-z ]+:", L[0]):
        while i < len(L) and L[i].strip():
            m = re.match(r"^Title:\s*(.*)", L[i], re.I)
            if m: title = m[1].strip() or L[min(i+1, len(L)-1)].strip()
            i += 1
    text = re.sub(r"/\*.*?\*/|\[\[.*?\]\]", "", "\n".join(L[i:]), flags=re.S); L = text.split("\n"); S = []; cur = dict(head=None, items=[]); i = 0; blank = True
    while i < len(L):
        l = L[i].strip()
        if not l: blank = True; i += 1; continue
        if re.match(r"^(INT|EXT|EST|INT\.?/EXT|I/E)[. ]", l, re.I) or re.match(r"^\.[A-Za-z0-9]", l) and blank: cur = dict(head=re.sub(r"\s*#.*#$", "", l.lstrip(".")), items=[]); S.append(cur); i += 1; blank = True; continue
        nxt = L[i+1].strip() if i+1 < len(L) else ""; q = re.match(r"^@?([A-Z0-9][A-Z0-9 .'&-]*?)\s*((?:\([^)]*\)\s*)*)\^?$", l)
        if blank and nxt and (q and re.search("[A-Z]", q[1]) and not TRANS.match(l) or l.startswith("@")):
            who = (q[1] if q else l[1:]).strip(); ex = " ".join(re.findall(r"\(([^)]*)\)", q[2] if q else "")); i += 1; par = ""; buf = []
            while i < len(L) and L[i].strip():
                w = L[i].strip()
                if w.startswith("(") and w.endswith(")"):
                    if buf: cur["items"].append(("say", who, ex, par, " ".join(buf))); buf = []
                    par = w[1:-1]
                else: buf.append(w)
                i += 1
            if buf: cur["items"].append(("say", who, ex, par, " ".join(buf)))
            continue
        blank = False
        if l.startswith(">") or TRANS.match(l): cur["items"].append(("trans", l.strip("> <")))
        elif re.match(r"^(SUPER|TITLE|CHYRON|CAPTION)\b", l): cur["items"].append(("title", re.sub(r'^[A-Z ]+[:.]\s*', "", l).strip('" ')))
        elif not re.match(r"^[=#]", l): cur["items"].append(("action", l.lstrip("!~- ").strip()))
        i += 1
    return title, S

def where(head):
    h = head.lower(); ins = not h.startswith("ext"); p = [x.strip() for x in re.split(r"\s+-+\s+", re.sub(r"^(int|ext|est|i/e)[./a-z]*\s*", "", re.sub(r"\(.*?\)", "", h)))]
    tod = next((t for t in ("morning", "evening", "night", "dusk", "dawn", "sunset", "midnight", "overcast", "afternoon", "day") if re.search(rf"\b{t}\b", p[-1] if len(p) > 1 else "")), None); body = p[:-1] if tod and len(p) > 1 else p
    for part in reversed(body):          # the most specific part comes last
        for k, v in SETMAP:
            if re.search(rf"\b{k}\b", part) and sets.SETS[v]["inside"] == ins: return v, tod
    for part in reversed(body):
        for k, v in SETMAP:
            if re.search(rf"\b{k}\b", part): return v, tod
    return (DEFAULT_IN if ins else DEFAULT_OUT), tod

def guess_cast(title, S):
    """first draft of cast.cine from ages and pronouns in the descriptions"""
    C = {}; txt = " ".join(t[1] for s in S for t in s["items"] if t[0] == "action")
    for s in S:
        for t in s["items"]:
            if t[0] == "say":
                for w in re.split(r"\s*&\s*| AND ", t[1]): C.setdefault(ident(w), dict(name=w, n=0))["n"] += 1
    out = ["# Who is in the film. Change anything here: see `cine list cast` for the options.", "# `# alias OTHER NAME = id` lets one character answer to several names in the script.", ""]; cols = ["mustard", "teal", "crimson", "sky", "olive", "lavender", "orange", "navy", "maroon", "mint"]; hair = ["darkbrown", "black", "lightbrown", "ginger", "blonde"]
    for i, (k, c) in enumerate(sorted(C.items(), key=lambda x: -x[1]["n"])):
        m = re.search(re.escape(c["name"].split()[-1])+r"[^.]{0,40}?,\s*(?:(early|mid|late)\s+)?(\d+)(s?)\b", txt, re.I); age = int(m[2])+(5 if m[3] else 0) if m else None; around = " ".join(re.findall(rf"\b{re.escape(c['name'].split()[-1])}\b.{{0,160}}", txt, re.I)).lower(); f = len(re.findall(r"\b(she|her|woman|girl|mother|mom)\b", around)); h = len(re.findall(r"\b(he|him|his|man|boy|father|dad)\b", around)); kin = re.search(rf"\b(?:(brother|son|father|dad|uncle|grandfather|boy)|(?:sister|daughter|mother|mom|aunt|grandmother|girl)),? {re.escape(c['name'].split()[-1])}\b", txt, re.I); W = re.search(r"\b(?:(WOMAN|GIRL|MOTHER|MOM|LADY|MRS|MS)|MAN|BOY|FATHER|DAD|MR)\b", c["name"]); fem = bool(W[1]) if W else not kin[1] if kin else f >= h if f+h else i % 2 == 0
        age = age or 35; kind = ("girl" if fem else "boy") if age < 14 else ("teen_girl" if fem else "teen_boy") if age < 18 else ("oldwoman" if fem else "oldman") if age >= 65 else ("woman" if fem else "man"); out.append(f"cast {k} = {kind} age={age}"+(f" topcolor={cols[i % len(cols)]} haircolor={hair[i % len(hair)]}" if age < 60 else ""))
    return "\n".join(out)+"\n"

class Stage:
    """writes one scene"""
    def __init__(s, sc, env, tod, ids, ali, macros, flash):
        s.o = []; s.env, s.tod, s.ids, s.ali, s.mac, s.flash = env, tod, ids, ali, macros, flash; s.sc = sc; s.here = []; s.pos = {}; s.pose = {}; s.gone = set(); s.last = None; s.n = 0; s.since = 0; s.open = False; s.shotsay = 0; s.acted = False
    def id(s, cue, ext=""):
        k = ident(cue); k = s.ali.get(k, k); m = re.search(r"\b(\d+)\b", ext or "")
        if m and k+m[1] in s.ids: return k+m[1]
        if s.flash and k+s.flash in s.ids: return k+s.flash
        return k if k in s.ids else None
    def find(s, t):
        """cast members named in a line of action, in order"""
        r = []
        for m in re.finditer(r"\b[A-Z][A-Za-z.']+(?: [A-Z][A-Za-z']+)?", t):
            for w in (m[0], m[0].split()[0], m[0].split()[-1]):
                k = s.id(re.sub(r"'s$|'$", "", w))
                if k:
                    if k not in r: r.append(k)
                    break
        return r
    def w(s, l): s.o.append(l)
    def place(s):
        I = s.sc["items"]; speak = {}
        for t in I:
            if t[0] == "say" and not re.search(r"V\.?O|O\.?S|O\.?C", t[2], re.I):
                for c in re.split(r"\s*&\s*| AND ", t[1]): k = s.id(c, t[2]); k and speak.__setitem__(k, speak.get(k, 0)+1)
        for t in I:
            if t[0] == "action":
                for k in s.find(t[1]): speak.setdefault(k, 0)
        P = sorted(speak, key=lambda k: -speak[k])[:6]; cx, cy = SPOT.get(s.env, (0, 0)); n = len(P); lay = {0: [], 1: [(0, 0)], 2: [(-.55, 0), (.55, 0)], 3: [(-.75, -.1), (.75, -.1), (0, .55)]}.get(n) or [(-.6, -.15), (.6, -.15), (-1.35, .45), (1.35, .45), (-.35, .85), (.5, .95)][:n]; wide = 1.45 if s.env in ("clearing",) else 1
        for k, (x, y) in zip(P, lay): s.pos[k] = (round(cx+x*wide, 2), round(cy+y, 2)); s.pose[k] = "stand"
        s.here = P
        for i, k in enumerate(P): x, y = s.pos[k]; f = P[1-i] if n > 1 and i < 2 else P[0] if n > 1 else None; s.w(f"set {k} {x},{y}"+(f" face={f}" if f else ""))
        crowd = {"gym": "extras 10 area=-6,3,6,4.6 clear=2 face=front", "classroom": "extras 8 seats=1 who=kids", "hallway": "extras 5 area=-6,-.2,6,1 clear=2.2 who=kids", "school": "extras 6 area=-7,1.2,7,3.6 clear=2 who=kids", "fence": "extras 5 area=-6,-.5,6,1 clear=2.4 who=kids"}.get(s.env)
        if crowd and not s.flash and s.tod != "night" or crowd and s.env == "gym": s.w(crowd)
        if "dress_"+s.env in s.mac: s.w("use dress_"+s.env)
    def shot(s, code): s.w(""); s.w("shot "+code); s.open = True; s.shotsay = 0; s.n += 1; s.acted = False
    def on(s): return [k for k in s.here if k not in s.gone]
    def group(s): A = s.on(); return " ".join(["group" if len(A) > 2 else "two" if len(A) == 2 else "ms", *A[:4]]) if A else "wide"
    def say(s, t):
        _, cue, ext, par, txt = t; names = [s.id(c, ext) for c in re.split(r"\s*&\s*| AND ", cue)]; names = [k for k in names if k]
        if not names: s.w(f"# {cue}: {txt}"); return
        off = bool(re.search(r"V\.?O|O\.?S|O\.?C", ext, re.I)); k = names[0]; tag = next((m for w, m in MOOD if w in par.lower()), None); to = s.find(par) if re.match(r"to ", par.lower()) else []; A = s.on(); txt = re.sub(r"\s+", " ", txt).replace("--", "—").replace("[", "(").replace("]", ")"); q = txt.strip("— .")
        if not q: return
        if k in s.gone and not off and k in s.here: s.gone.discard(k); s.o.append(f"set {k} {s.pos[k][0]},{s.pos[k][1]}"); s.open = False; A = s.on()
        if not off and k not in s.here:       # more people than the frame was laid out for
            off = True
        bang = txt.rstrip("\"'").endswith("!"); tag = tag or ("excited" if bang and not txt.isupper() else "shout" if bang else None); words = len(txt.split())
        if off:
            if not s.open or s.shotsay >= 3: s.shot(s.group()+(" move=push" if s.n % 2 else ""))
            s.w(f"{k} ({', '.join(x for x in (tag if tag in ('whisper', 'shout', 'radio') else None, 'vo') if x)}): {txt}"); s.shotsay += 1; return
        other = to[0] if to and to[0] in A and to[0] != k else s.last if s.last in A and s.last != k else next((m for m in A if m != k), None); s.since += 1
        if not s.open or s.shotsay and (k != s.last or s.shotsay >= 2) and not (s.shotsay == 1 and words <= 4 and s.first == "group") or s.acted:
            if s.since == 1 or s.since % 9 == 0: s.shot(s.group()+(" move=push" if s.since == 1 else "")); s.first = "group"; s.since == 1 and None
            else:
                z = "cu" if words <= 6 and s.since % 3 == 0 or tag in ("whisper", "cry", "tender", "sad", "quiet") else "ots" if other and s.since % 4 in (1, 2) and len(A) > 1 else "mcu"; s.shot(f"{z} {k}"+(f" {other}" if z == "ots" else "")+(" move=push" if s.since % 5 == 0 else "")); s.first = z
        for m in names: s.w(("" if m == names[0] else "@.35 ")+f"{m}"+(f" ({tag})" if tag else "")+f": {txt}"+(f" [to={other}]" if to and other else ""))
        s.last = k; s.shotsay += 1
    def action(s, t):
        who = s.find(t); low = t.lower(); A = s.on(); done = []; subj = None; W = [k for k in who if k in A]; s.w(""); 
        for l in _wrap(t): s.w("# "+l)
        words = len(t.split()); d = max(1.8, min(6.5, words*.21)); pre = []; quick = words <= 9 and s.open and s.shotsay
        for sen in re.split(r"(?<=[.!?])\s+", t):
            q = s.find(sen); m = re.match(r"\s*(?:they|both)\b", sen, re.I); g = A[:2] if m else [q[0]] if q else [subj] if subj and re.match(r"\s*(?:she|he|it)\b", sen, re.I) else []; subj = g[0] if len(g) == 1 else subj; g = [k for k in g if k in A]
            if not g: continue
            lo = sen.lower()
            for rx, kind, v in MOVE:
                if re.search(rx, lo):
                    tg = next((k for k in q[1:] if k in A), None)
                    if kind == "exit": [pre.append((f"{k} {v} {'right' if s.pos[k][0] >= SPOT.get(s.env, (0, 0))[0] else 'left'}", 1)) for k in g]; s.gone |= set(g)
                    elif tg: pre.append((f"{g[0]} {v} {tg}", 1))
                    break
            else:
                hit = next((v for rx, v in VERB if re.search(rx, lo)), None); at = re.search(r"\b(?:looks?|glances?|turns?) (?:back |over |sideways )?(?:at|to)\b", lo); tg = next((k for k in q if k in A and k not in g), None)
                if at and (tg or len(g) == 2): [pre.append((f"{k} look {tg or g[1-i]}", 0)) for i, k in enumerate(g)]
                elif hit == "point": pre.append((f"{g[0]} point {tg}" if tg else f"{g[0]} point front", 0))
                elif hit: [pre.append((f"{k} {hit}", 0)) for k in g]
        snd = [n for rx, n in SOUND if re.search(rx, low)][:2]
        if quick and not any(m for _, m in pre): [s.w(("" if i else "")+p) for i, (p, _) in enumerate(pre)]; [s.w("sfx "+n) for n in snd]; pre and s.w("wait .5"); return
        z = " ".join(W[:3]); mv = " move=push" if s.n % 3 == 0 else " move=track" if s.n % 3 == 1 else ""
        s.shot((("wide" if any(m for _, m in pre) or s.n == 0 else "ms" if len(W) == 1 else "two" if len(W) == 2 else "group")+" "+z if W else "wide "+" ".join(A[:4])).strip()+mv); s.acted = True
        for p, _ in pre: s.w(p)
        for n in snd: s.w("sfx "+n+(" vol=.6" if n in ("ticks", "hum") else ""))
        s.w(f"wait {d:.1f}")
    def run(s):
        s.first = ""; s.place(); I = s.sc["items"]
        if I and I[0][0] in ("say", "title") or not I: s.shot(("wide "+" ".join(s.on()[:4])).strip()+" move=push"); s.w("wait 1.2"); s.since = 1; s.acted = I and I[0][0] == "say"
        for t in I:
            if t[0] == "say": s.say(t)
            elif t[0] == "action": s.action(t[1])
            elif t[0] == "title":
                if not s.open: s.shot("wide")
                s.w(f'title "{t[1].replace(chr(34), chr(39))}"')
            elif t[0] == "trans":
                x = t[1].upper(); s.w("# "+t[1])
                if s.open:
                    if x.startswith("WHITE"): s.w("fx whiteout dur=.7"); s.w("sfx reset")
                    elif "BLACK" in x or "FADE OUT" in x or "THE END" in x: s.w("fade out 1.2")
        return s.o
def _wrap(t, n=110):
    o = [""]; 
    for w in t.split(): o[-1] = (o[-1]+" "+w).strip() if len(o[-1])+len(w) < n else o[-1]; len(o[-1]) and not o[-1].endswith(w) and o.append(w)
    return o

def convert(text, cast_text=None, title=None):
    """-> title, cast code, [(file stem, code)]"""
    t, S = parse(text); t = title or t; C = cast_text or guess_cast(t, S); ids = set(re.findall(r"^\s*cast\s+(\w+)", C, re.M)); ali = {ident(a): b for a, b in re.findall(r"^#\s*alias\s+(.+?)\s*=\s*(\w+)\s*$", C, re.M)}; mac = set(re.findall(r"^\s*define\s+(\w+)", C, re.M)); out = []; tod = "day"
    for i, sc in enumerate(S, 1):
        env, td = where(sc["head"]); tod = td or tod; fl = re.search(r"\((?:.*)(?:YEARS? (?:AGO|EARLIER)|FLASHBACK)", sc["head"], re.I); nums = sorted({m[1] for k in ids for m in [re.search(r"(\d+)$", k)] if m}); slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"^(int|ext|i/e)[./a-z]*\s*", "", sc["head"].lower())).strip("-")[:44]; o = [f"# {i}. {sc['head']}"]; m = f"room_{ident(re.sub(chr(39)+'s?', '', sc['head'].split(' - ')[-2] if ' - ' in sc['head'] else sc['head']))}"; full = [k for k in re.findall(r"^#\s*set\s+(.+?)\s*=\s*(.+?)\s*$", C, re.M) if k[0].lower() in sc["head"].lower()]; extra = ""
        if full: p = full[0][1].split(); env = p[0]; extra = " "+" ".join(p[1:]) if len(p) > 1 else ""
        o.append(f"scene {env} {tod}{extra}"+(" look=memory" if fl else "")); st = Stage(sc, env, tod, ids, ali, mac, nums[0] if fl and nums else None); o += st.run(); out.append((f"{i:03d}-{slug}", "\n".join(o).rstrip()+"\n"))
    return t, C, out
def main(src, folder, title=None):
    d = pathlib.Path(folder); c = d/"cast.cine"; text = pathlib.Path(src).read_text(encoding="utf-8-sig"); old = c.read_text(encoding="utf-8") if c.exists() else None; t, C, out = convert(text, old, title); (d/"scenes").mkdir(parents=True, exist_ok=True); old or c.write_text(C, encoding="utf-8"); kept = 0; from .lang import SceneError; bad = []; tot = 0
    hand = {f.stem[:3]: f.stem for f in (d/"scenes").glob("[0-9][0-9][0-9]-*.cine") if "# hand-made" in f.read_text(encoding="utf-8")}; out = [(hand.get(n[:3], n), c) for n, c in out]      # scenes marked "# hand-made" are never overwritten
    for n, code in out:
        p = d/"scenes"/f"{n}.cine"; code = f'movie "{t} - {n[:3]}"\ninclude ../cast.cine\n\n'+code
        try: tot += sum(x["spec"]["dur"] for x in plan.plan(code, p.name, str(d/"scenes"), tts=False).shots)
        except SceneError as e: bad.append(str(e))
        if p.exists() and "# hand-made" in p.read_text(encoding="utf-8"): kept += 1; continue
        p.write_text(code, encoding="utf-8")
    (d/"movie.cine").write_text(f'# The whole film. Every scene is its own file in scenes/.\nmovie "{t}"\n'+"".join(f"include scenes/{n}.cine\n" for n, _ in out)+f'movie "{t}"\n', encoding="utf-8"); [f.unlink() for f in (d/"scenes").glob("[0-9][0-9][0-9]-*.cine") if f.stem not in {n for n, _ in out} and "# hand-made" not in f.read_text(encoding="utf-8")]; print(f"{len(out)} scenes, about {int(tot//3600)}h{int(tot//60%60):02d}m, in {d}"+(f" ({kept} hand-made scenes kept)" if kept else "")); [print("  ! "+b) for b in bad]
