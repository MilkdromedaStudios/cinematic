"""The render pipeline: plan -> assets -> parallel workers -> per-shot segments -> sound -> film.
Everything is content addressed: re-running renders only what changed, and an interrupted render continues."""
import collections, concurrent.futures as cf, hashlib, json, math, os, pathlib, queue, re, shutil, subprocess, sys, threading, time
from . import RENDER_REV, assets, audio, ff, hw, plan, titles
from .config import CACHE, HOME, WORK, ensure
class RenderError(Exception): pass
def h(*a, n=16): return hashlib.sha1(json.dumps(a, sort_keys=True, default=float).encode()).hexdigest()[:n]
def slug(t): return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:48] or "film"
def hms(s): s = int(max(0, s)); return f"{s//3600}h{s//60%60:02d}m" if s >= 3600 else f"{s//60}m{s%60:02d}s" if s >= 60 else f"{s}s"
def jdump(o, p): t = pathlib.Path(f"{p}.{os.getpid()}.tmp"); t.write_text(json.dumps(o, default=float), encoding="utf-8"); _replace(t, p)
def _replace(a, b):
    for i in range(20):          # Windows refuses while another process has the file open
        try: return os.replace(a, b)
        except PermissionError: time.sleep(.05*(i+1))
    os.replace(a, b)
def _rm(p):
    for i in range(8):
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p); return
        except FileNotFoundError: return
        except OSError: time.sleep(.1*(i+1))

class Log:
    """one live status line on a terminal, plain lines elsewhere"""
    def __init__(s, quiet=False): s.tty = sys.stdout.isatty() and not quiet; s.q = quiet; s.last = 0; s.lock = threading.Lock(); s.n = 0
    def say(s, m):
        with s.lock: print(("\r"+" "*s.n+"\r" if s.tty and s.n else "")+m, flush=True); s.n = 0
    def live(s, m):
        if s.q: return
        with s.lock:
            if s.tty: w = shutil.get_terminal_size((100, 20)).columns-1; m = m[:w]; print("\r"+m+" "*max(0, s.n-len(m)), end="", flush=True); s.n = len(m)
            elif time.time()-s.last > 20: s.last = time.time(); print(m, flush=True)

class Worker:
    def __init__(s, args, q, extra=None):
        s.q, s.pid, s.shot, s.rss, s.tail = q, None, None, 0, collections.deque(maxlen=25); s.p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**hw.env(), **(extra or {})}, text=True, encoding="utf-8", errors="replace", creationflags=0x4000 if os.name == "nt" else 0); s.pid = s.p.pid; threading.Thread(target=s.read, daemon=True).start()
    def read(s):
        for l in s.p.stdout:
            i = l.find("@@{")
            if i < 0: l.strip() and s.tail.append(l.rstrip()); continue
            try: m = json.loads(l[i+2:])
            except ValueError: continue
            if m["k"] == "hello": s.pid = m["pid"]
            s.rss = m.get("rss", s.rss); s.shot = m.get("shot", s.shot); s.q.put((s, m))
        s.q.put((s, dict(k="exit", rc=s.p.wait())))
    def kill(s):
        if s.p.poll() is None: s.p.kill()

class Engine:
    def __init__(s, film, S, out, log, keep=False, only=None, board=False, encoder="auto", srt=True, sound=True, bloom=.16):
        ensure(); s.film, s.S, s.out, s.log, s.keep, s.board, s.srt, s.sound = film, S, pathlib.Path(out), log, keep, board, srt, sound; s.shots = [x for i, x in enumerate(film.shots, 1) if not only or i in only]; s.dir = WORK/slug(film.movie["title"]); s.q = queue.Queue(); s.enc = encoder; s.bloom = bloom; s.workers = []; s.errors = {}
        s.vis = {k: S[k] for k in ("res", "spp", "engine", "tex", "subdiv", "blur", "bounces", "detail", "fmt", "step", "quality")}
        for x in s.shots:
            x["h"] = h(RENDER_REV, _src_rev(), x["spec"], s.vis, board); x["dir"] = s.dir/"shots"/x["h"]; n = x["spec"]["n"]; x["frames"] = sorted({min(n-1, int(n*(.45 if board == 1 else .04+.92*i/(board-1)))) for i in range(board)}) if board else list(range(math.ceil(n/S["step"]))); x["grade"] = dict(look=x["post"]["look"], bloom=bloom, grain=0 if S["quality"] in ("draft", "preview", "low") else 1, calm=2 if S["spp"] < 24 else 1 if S["spp"] < 100 else 0, tween=S["step"] > 1 and not board, sharp=S["quality"] in ("draft", "preview", "low"))
            x["seg"] = s.dir/"segments"/(h(x["h"], x["post"], x["grade"], S["crf"], S["res"], 5)+".mp4"); x["ext"] = ".jpg" if S["fmt"] == "JPEG" else ".png"
    def have(s, x): return {i for i in x["frames"] if (x["dir"]/("f%05d%s" % (i, x["ext"]))).exists()}

    # ---- stage 1: assets, characters, sets
    def prepare(s, extra_ok=True):
        need = [x for x in s.shots if s.board or not x["seg"].exists()]; T = s.S["tex"]
        if not need: return
        bad = assets.fetch([x["spec"] for x in need], T, any(x["spec"]["actors"] or x["spec"]["extras"] for x in need)); bad and s.log.say(f"  ! {len(bad)} assets unavailable, using plain stand-ins"); items = {}
        for x in need:
            P = x["spec"]; k = json.dumps(P["set"], sort_keys=True); items.setdefault(k, dict(k="env", set=P["set"], name=f"{P['set']['env']} ({P['set']['tod']})"))
            for n, a in P["actors"].items(): items.setdefault(json.dumps(a["rec"], sort_keys=True), dict(k="char", rec=a["rec"], name=n))
            for a in P["extras"]: items.setdefault(json.dumps(a["rec"], sort_keys=True), dict(k="char", rec=a["rec"], name="extra"))
        mark = CACHE/"prep"; mark.mkdir(parents=True, exist_ok=True); m = lambda i: mark/h(i.get("rec"), i.get("set"), T, s.S["detail"], _src_rev()); todo = [i for i in items.values() if not (m(i).exists() and os.path.exists(m(i).read_text(encoding="utf-8")))]
        if not todo: return
        todo.sort(key=lambda i: i["k"] == "char"); d = s.dir/"prep"; _rm(d); d.mkdir(parents=True); jdump(dict(items=todo, claims=os.fspath(d)), d/"prep.json"); S = dict(s.S, threads=max(1, hw.cores()//2)); jdump(S, d/"settings.json"); n = max(1, min(len(todo), hw.cores()//2 or 1, 6, int(hw.ram()[1]/1800))); s.log.say(f"  building {sum(i['k'] == 'env' for i in todo)} sets and {sum(i['k'] == 'char' for i in todo)} characters with {n} process{'es' if n > 1 else ''}"); q = queue.Queue(); W = [Worker(hw.command("prep", d/"prep.json", d/"settings.json"), q) for _ in range(n)]; live = n; done = 0; retry = 0
        try:
            while live:
                w, e = q.get()
                if e["k"] == "prep": done += 1; m(todo[e["i"]]).write_text(e["path"], encoding="utf-8"); s.log.live(f"  prepared {done}/{len(todo)}: {todo[e['i']]['name']}")
                elif e["k"] == "error": raise RenderError(f"while building '{e['shot']}': {e['msg']}\n{e['tb']}")
                elif e["k"] == "exit":
                    live -= 1
                    if e["rc"] not in (0, None):
                        retry += 1
                        if retry > 3: raise RenderError("Blender stopped while building characters or sets:\n"+"\n".join(w.tail))
                        for l in d.glob("prep*.lock"):
                            i = int(l.stem[4:])
                            if l.read_text() == str(w.pid) and not m(todo[i]).exists(): _rm(l)
                        W.append(Worker(hw.command("prep", d/"prep.json", d/"settings.json"), q)); live += 1
        finally: [w.kill() for w in W]
        _rm(d)

    # ---- stage 2: frames
    def render(s):
        t0 = time.time(); S = s.S; need = [x for x in s.shots if s.board or not x["seg"].exists()]; uniq = {}
        for x in need: uniq.setdefault(x["h"], x)
        need = list(uniq.values()); live = {x["dir"].name for x in s.shots}; root = s.dir/"shots"; root.mkdir(parents=True, exist_ok=True); (s.dir/"segments").mkdir(exist_ok=True); claims = s.dir/"claims"; _rm(claims); claims.mkdir()
        chunks = []; left = {}; size = max(6, min(48, int(S.get("chunk") or (10 if S["blur"] else 16))))
        for n, x in enumerate(need):
            x["dir"].mkdir(exist_ok=True); jdump(dict(x["spec"], id=x["h"]), x["dir"]/"shot.json"); have = s.have(x); todo = [i for i in x["frames"] if i not in have]; left[x["h"]] = set(todo); x["todo"] = len(todo)
            for k in range(0, len(todo), size): chunks.append(dict(id=f"{x['h']}_{k}", shot=x["h"], dir=os.fspath(x["dir"]), frames=todo[k:k+size], n=n))
        total = sum(len(v) for v in left.values()); reused = len(s.shots)-len(need); s.log.say(f"  {len(s.shots)} shots, {total} frames to render"+(f", {reused} already done" if reused else "")); s.enc = None if s.board else ff.encoder(s.enc); ex = cf.ThreadPoolExecutor(2 if hw.cores() > 4 else 1); futs = []
        if s.enc: s.log.say(f"  encoder {s.enc}")
        def finish(x): 
            if not s.board: futs.append(ex.submit(s.segment, x))
        for x in need:
            if not left[x["h"]]: finish(x)
        try:
            if chunks:
                jdump(dict(chunks=chunks, claims=os.fspath(claims)), s.dir/"job.json"); jdump(S, s.dir/"settings.json"); s.loop({x["h"]: x for x in need}, chunks, claims, left, total, finish, t0)
        finally:
            for w in s.workers: w.kill()
        n = sum(1 for f in futs if not f.done()); n and s.log.say(f"  finishing {n} segment{'s' if n > 1 else ''}")
        for f in futs: f.result()
        ex.shutdown(); _rm(claims); s.took = time.time()-t0
        if s.errors:
            for k, e in s.errors.items(): x = uniq[k]; s.log.say(f"\n! shot {x['id']} ({x['src']}, line {x['line']}): {e['msg']}\n{e.get('tb', '')}")
            raise RenderError(f"{len(s.errors)} shot(s) failed; the others are finished and kept. Fix the scene code and run the same command again.")
    def spawn(s):
        S = s.S; g = S.get("gpus", 1); used = [w.gpu for w in s.workers if w.p.poll() is None]; i = min(range(g), key=used.count) if g > 1 else 0
        if g > 1: p = s.dir/f"settings{i}.json"; jdump(dict(S, gpu=i), p)
        else: p = s.dir/"settings.json"
        w = Worker(hw.command("render", s.dir/"job.json", p), s.q); w.gpu = i; s.workers.append(w); return w
    def loop(s, by, chunks, claims, left, total, finish, t0):
        S = s.S; goal = min(S["workers"], len(chunks)); done = 0; crashes = collections.Counter(); recent = collections.deque(maxlen=60); peak = S["need_mb"]; s.spawn(); warm = False; todo = {c["id"]: c for c in chunks}; crash_total = 0; cpu = False
        alive = lambda: [w for w in s.workers if w.p.poll() is None]
        while True:
            try: w, e = s.q.get(timeout=5)
            except queue.Empty: w, e = None, dict(k="tick")
            k = e["k"]
            if k == "hello": s.log.say(f"  worker on {e['backend']}"+(f" ({', '.join(sorted(set(e['devices'])))})" if e["devices"] else f" ({S['threads'] or hw.cores()} threads)" if e["backend"] == "CPU" else ""))
            elif k == "frame":
                x = by[e["shot"]]; L = left[e["shot"]]; done += 1; L.discard(e["i"]); recent.append((time.time(), 1)); peak = max(peak if warm else 0, e["rss"]); warm = True
                if not L: finish(x)
                r = len(recent)/max(.5, recent[-1][0]-recent[0][0]) if len(recent) > 3 else done/(time.time()-t0); s.log.live(f"  {done*100//max(1, total):3d}%  frame {done}/{total}  {1/r if r else 0:.2f} s/frame  {len(alive())} worker{'s' if len(alive()) != 1 else ''}  left {hms((total-done)/max(r, 1e-6))}"); s.rate = 1/r if r else 0
            elif k == "chunk": todo.pop(e["id"], None)
            elif k == "fallback": cpu = True; s.log.say(f"  ! GPU rendering failed ({e['why']}); continuing on the processor"); goal = 1
            elif k == "error" and not e["gpu"]:
                w.told = True; crashes[e["shot"]] += 1
                if crashes[e["shot"]] >= 2: s.fail(e["shot"], e, todo, claims)
            elif k == "exit":
                rc = e["rc"]; mine = [l for l in claims.glob("*.lock") if _read(l) == str(w.pid) and l.stem in todo]; bad = rc not in (0, 75)
                if bad and mine:
                    c = todo[mine[0].stem]; crashes[c["shot"]] += 1; oom = rc in (-9, 137, 0xC0000017, 3221225495); s.log.say(f"  ! a render process stopped (code {rc}"+(", out of memory" if oom else "")+"); retrying")
                    if oom and goal > 1: goal -= 1
                    if crashes[c["shot"]] >= 3: s.fail(c["shot"], dict(msg=f"Blender stopped with code {rc}", tb="\n".join(w.tail)), todo, claims)
                crash_total += bad and not getattr(w, 'told', False)      # an error it explained is not a crash
                if crash_total > 12+len(by)//10: raise RenderError("Blender keeps stopping:\n"+"\n".join(w.tail))
                for l in mine: _rm(l)
                s.workers.remove(w)
            open_ = [c for c in todo.values() if c["shot"] not in s.errors and left[c["shot"]]]
            if not open_ and not alive(): return
            free = [c for c in open_ if not (claims/f"{c['id']}.lock").exists()]
            if free and len(alive()) < goal:
                n = len(alive()); av = hw.ram()[1]
                if n == 0 or warm and av > peak*1.15+700 and _vram_ok(S): s.spawn(); warm = warm and n == 0
    def fail(s, k, e, todo, claims):
        if k in s.errors: return
        s.errors[k] = e; s.log.say(f"  ! giving up on one shot: {e['msg'][:160]}")
        for i in [c["id"] for c in todo.values() if c["shot"] == k]: (claims/f"{i}.lock").exists() or (claims/f"{i}.lock").write_text("0")

    # ---- stage 3: segments, sound, assembly
    def segment(s, x):
        S = s.S; W, H = S["res"]; fps = x["spec"]["fps"]; n = x["spec"]["n"]; ff.encode_segment(os.fspath(x["dir"]/("f%05d"+x["ext"])), f"{fps/S['step']:.6f}", n, x["seg"], x["post"], W, H, fps, S["crf"], s.enc, x["grade"], titles.overlays(x["post"], W, H, x["spec"]["dur"]))
        for y in s.shots:      # identical pictures used twice in the film
            if y is not x and y["h"] == x["h"] and not y["seg"].exists(): ff.encode_segment(os.fspath(x["dir"]/("f%05d"+x["ext"])), f"{fps/S['step']:.6f}", n, y["seg"], y["post"], W, H, fps, S["crf"], s.enc, y["grade"], titles.overlays(y["post"], W, H, y["spec"]["dur"]))
        x["seg"].with_suffix(".enc").write_text(s.enc or "", encoding="utf-8"); s.keep or _rm(x["dir"])
    def assemble(s):
        s.out.parent.mkdir(parents=True, exist_ok=True); wav = srt = None
        if s.sound: s.log.live("  mixing sound"); wav = s.dir/"mix.wav"; audio.mix(s.shots, os.fspath(wav), lambda p: s.log.live(f"  mixing sound {p*100:.0f}%"))
        if s.srt:
            srt = s.out.with_suffix(".srt")
            if not audio.write_srt(s.shots, srt): _rm(srt); srt = None
        encs = {_read(x["seg"].with_suffix(".enc")) for x in s.shots}; re_ = (s.enc or ff.encoder("auto"), s.S["crf"]) if len(encs) > 1 else None; s.log.live("  assembling"); ff.join([x["seg"] for x in s.shots], wav, s.out, s.film.movie["title"], srt, re_); wav and _rm(wav)
        keep = {x["seg"].stem for x in s.shots}; return s.out
    def sheet(s):
        """storyboard: one frame per shot"""
        from PIL import Image, ImageDraw
        W = 480; H = round(W*s.S["res"][1]/s.S["res"][0]); F = [(x, f) for x in s.shots for f in x["frames"]]; k = int(s.board); n = len(F); c = min(6, k) if k > 1 else 1 if n == 1 else 2 if n < 5 else 3 if n < 13 else 4; outs = []; ft = titles._font(15); lot = 40//c*c
        for p in range(0, n, lot):
            G = F[p:p+lot]; r = math.ceil(len(G)/c); im = Image.new("RGB", (c*W, r*(H+24)), (16, 16, 18)); d = ImageDraw.Draw(im)
            for i, (x, fr) in enumerate(G):
                a = Image.open(x["dir"]/("f%05d%s" % (fr, x["ext"]))).convert("RGB").resize((W, H), Image.LANCZOS); X, Y = i % c*W, i//c*(H+24); im.paste(a, (X, Y)); d.text((X+6, Y+H+3), f"{int(x['id'])}  {x['spec']['cam']['kind']} {' '.join(x['spec']['cam']['on'])}  {x['spec']['dur']:.1f}s  line {x['line']}", font=ft, fill=(220, 220, 215))
            o = s.out if n <= lot else s.out.with_stem(f"{s.out.stem}-{p//lot+1}"); o.parent.mkdir(parents=True, exist_ok=True); im.save(o, quality=90); outs.append(o)
        return outs
    def clean(s):
        """drop work files of earlier versions of this film"""
        live = {x["seg"].stem for x in s.shots}
        for f in (s.dir/"segments").glob("*"): f.stem.split(".")[0] in live or _rm(f)
        live = {x["h"] for x in s.shots}
        for f in (s.dir/"shots").glob("*"): f.name in live or _rm(f)
def _read(p):
    try: return pathlib.Path(p).read_text(encoding="utf-8")
    except OSError: return ""
def _vram_ok(S):
    if not S.get("need_vram"): return True
    g = hw._nvidia(); return not g or min(x["free"] for x in g) > S["need_vram"]
_rev = []
def _src_rev():
    """fingerprint of the drawing code: editing the engine re-renders, editing the CLI does not"""
    if not _rev: d = pathlib.Path(__file__).parent; _rev.append(h(*[hashlib.sha1((d/"blender"/f).read_bytes().replace(b"\r", b"")).hexdigest() for f in ("kit.py", "chars.py", "anim.py", "props.py", "envs.py", "fx.py", "camera.py", "lips.py", "body.py", "skin.py", "strands.py", "shine.py")]+[hashlib.sha1((d/"sets.py").read_bytes().replace(b"\r", b"")).hexdigest()]))
    return _rev[0]

def make(text, src="scene code", base=".", out=None, log=None, quality=None, engine="auto", device="auto", res=None, fps=None, samples=None, workers=None, threads=None, step=None, only=None, board=False, encoder="auto", keep=False, sound=True, fresh=False):
    """render scene code to a video (or a storyboard image). Returns the path written"""
    ensure(); log = log or Log(); t = time.time(); film = plan.plan(text, src, base, dict(fps=fps), tts=not board); m = film.movie; H = hw.detect(); q = quality or (m.get("quality") if m.get("quality") not in (None, "auto") else None)
    if board: q = quality or "low"
    S = hw.settings(H, q, m.get("engine", "auto") if engine == "auto" else engine, device, res or (None if quality in ("draft", "preview") else m.get("res")), samples or m.get("samples"), workers, threads, 1 if board else step); D = sum(x["spec"]["dur"] for x in film.shots)
    if board: S.update(blur=False); board and not res and S.update(res=[640, 360])
    ext = ".jpg" if board else ".mp4"; out = pathlib.Path(out or f"out/{slug(m['title'])}{'-board' if board else '' if S['quality'] in ('rtx', 'high', 'ultra', 'medium') else '-'+S['quality']}{ext}"); log.say(f"{m['title']}: {len(film.shots)} shots, {hms(D)} | {S['quality']} {S['res'][0]}x{S['res'][1]} {m['fps'] if not fps else fps:g} fps, {S['spp']} samples, {S['engine']} on {'CPU' if H['backend'] == 'CPU' or device == 'cpu' else H['backend']}, up to {S['workers']} worker{'s' if S['workers'] > 1 else ''}")
    E = Engine(film, S, out, log, keep, only, board, encoder, sound=sound); fresh and _rm(E.dir); E.prepare(); E.render(); r = E.sheet() if board else E.assemble(); log.say(f"  wrote {', '.join(map(str, r)) if board else r}  ({hms(time.time()-t)}, {(pathlib.Path(r[0] if board else r).stat().st_size)/1e6:.1f} MB)"); E.workers = []; return r[0] if board else r, E
