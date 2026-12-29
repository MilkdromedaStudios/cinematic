"""Command line. `cine` alone opens the paste prompt; everything else is a sub-command."""
import argparse, os, pathlib, sys, time
from . import __version__
from .config import CACHE, HOME, PRESETS, ROOT, WORK
from .lang import SceneError

def _read(p):
    f = pathlib.Path(p)
    if not f.is_file(): raise SceneError(f"no such file: {p}")
    return f.read_text(encoding="utf-8-sig"), f.name, os.fspath(f.resolve().parent)
def _paste():
    print("Paste scene code. Finish with a line containing only  go  (or "+("Ctrl+Z then Enter" if os.name == "nt" else "Ctrl+D")+").", flush=True); L = []
    for l in sys.stdin:
        if l.strip().lower() == "go": break
        L.append(l)
    return "".join(L)
def _shots(s):
    if not s: return None
    o = set()
    for p in s.split(","): a, _, b = p.partition("-"); o |= set(range(int(a), int(b or a)+1))
    return o
def _res(s):
    if not s: return None
    try: a, b = s.lower().split("x"); return int(a), int(b)
    except ValueError: raise SceneError("--res looks like 1920x1080")

def _opts(p, board=False):
    p.add_argument("-o", "--out", help="output file"); p.add_argument("-q", "--quality", choices=[*PRESETS, "auto"], help="preset (default: the film's own, else chosen for this computer)"); p.add_argument("--res", help="WxH"); p.add_argument("--fps", type=float); p.add_argument("--samples", type=int); p.add_argument("--engine", choices=["auto", "cycles", "eevee"], default="auto"); p.add_argument("--device", choices=["auto", "gpu", "cpu", "optix", "cuda", "hip", "metal", "oneapi"], default="auto"); p.add_argument("--workers", type=int, help="parallel render processes"); p.add_argument("--threads", type=int, help="CPU threads per process"); p.add_argument("--shots", help="only these, e.g. 1-4,9"); p.add_argument("--fresh", action="store_true", help="ignore earlier work")
    if board: p.add_argument("--frames", type=int, default=1, choices=range(1, 13), metavar="N", help="pictures per shot; 3 shows start, middle and end")
    if not board: p.add_argument("--step", type=int, help="render every n-th frame"); p.add_argument("--encoder", default="auto", help="auto, cpu, h264_nvenc, h264_qsv, h264_amf, h264_vaapi, h264_videotoolbox"); p.add_argument("--keep", action="store_true", help="keep rendered frames"); p.add_argument("--silent", action="store_true", help="no sound")

def _make(a, text, src, base, quality=None, board=False):
    from .engine import make
    q = a.quality or quality; q = None if q == "auto" else q; r, _ = make(text, src, base, a.out, None, q, a.engine, a.device, _res(a.res), a.fps, a.samples, a.workers, a.threads, getattr(a, "step", None), _shots(a.shots), a.frames if board else False, getattr(a, "encoder", "auto"), getattr(a, "keep", False), not getattr(a, "silent", False), a.fresh); return r

def doctor():
    from . import ff, hw
    d = hw.detect(True); t, av = hw.ram(); print(f"cine {__version__} on {d['os']}, Python {sys.version.split()[0]}\nBlender   {d['blender']} ({d['via']})\nCPU       {d['cpu']}, {d['cores']} threads usable\nRAM       {t/1000:.1f} GB, {av/1000:.1f} GB free")
    print(f"GPU       {', '.join(d['devices']) or 'none usable'} -> Cycles uses {d['backend']}"+"".join(f"\n          {g['name']}: {g['total']/1000:.0f} GB, {g['free']/1000:.0f} GB free" for g in d["nvidia"])); print(f"EEVEE     {d['eevee'] or 'not available'}"+("" if d["eevee_hw"] else " (software, Cycles is used instead)" if d["eevee_ok"] else "")); print(f"FFmpeg    {ff.ffmpeg()} -> {ff.encoder('auto')}")
    for q in PRESETS: S = hw.settings(d, q); print(f"  {q:8s}{S['res'][0]}x{S['res'][1]:<6d}{S['spp']:4d} samples  {S['engine']:7s} {S['workers']} worker{'s' if S['workers'] > 1 else ' '} {'motion blur' if S['blur'] else ''}")
    print(f"automatic quality: {hw.settings(d)['quality']}"); n = sum(f.stat().st_size for f in HOME.rglob("*") if f.is_file())/1e9 if HOME.exists() else 0; print(f"files     {HOME} ({n:.1f} GB)")

def listing(what):
    from . import plan, sets, audio, cast
    P = lambda t, l: print(f"{t}:\n  "+", ".join(sorted(l)))
    if what in ("all", "sets"):
        print("sets:")
        for k, v in sets.SETS.items(): print(f"  {k:10s} marks: {' '.join(v['marks'])}"+(f" | seats: {' '.join(sets.SEATS.get(k, {}))}" if sets.SEATS.get(k) else "")+(f" | surfaces: {' '.join(sets.SURF.get(k, {}))}" if sets.SURF.get(k) else ""))
        P("other names", [f"{a}={b}" for a, b in sets.ALIASES.items()])
    if what in ("all", "cast"): P("cast kinds", cast.KINDS); P("cast options", cast.REC)
    if what in ("all", "moves"): P("moves", plan.ALLV-plan.names("MOODS")); P("moods", plan.names("MOODS")); 
    if what in ("all", "props"): P("props", plan.prop_names())
    if what in ("all", "fx"): P("fx", plan.FXK)
    if what in ("all", "sound"): P("sfx", audio.SFX); P("music", audio.MUSIC); P("ambience", audio.AMB)

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for f in (sys.stdout, sys.stderr): hasattr(f, "reconfigure") and f.reconfigure(encoding="utf-8", errors="replace")
    if argv and pathlib.Path(argv[0]).suffix in (".cine", ".txt") and os.path.isfile(argv[0]): argv = ["render", *argv]      # drag a file onto the launcher
    p = argparse.ArgumentParser(prog="cine", description="Scene code in, 3D film out."); p.add_argument("--version", action="version", version=__version__); s = p.add_subparsers(dest="cmd")
    for n, hlp in (("render", "render scene code to video"), ("preview", "fast, rough video"), ("board", "storyboard: one picture per shot")): q = s.add_parser(n, help=hlp); q.add_argument("file", nargs="?", help="scene code file; '-' reads standard input; omit to paste"); _opts(q, n == "board")
    q = s.add_parser("check", help="check scene code and show its timing, without rendering"); q.add_argument("file"); q = s.add_parser("import", help="turn a Fountain screenplay into scene code"); q.add_argument("file"); q.add_argument("-o", "--out", required=True, help="folder"); q.add_argument("--title")
    s.add_parser("doctor", help="show hardware and the settings chosen for it"); q = s.add_parser("list", help="names usable in scene code"); q.add_argument("what", nargs="?", default="all", choices=["all", "sets", "cast", "moves", "props", "fx", "sound"]); q = s.add_parser("clean", help="delete work files"); q.add_argument("--all", action="store_true", help="also the character, set and voice caches")
    q = s.add_parser("join", help="join finished videos made with the same settings"); q.add_argument("files", nargs="+"); q.add_argument("-o", "--out", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd is None:
            print(f"cine {__version__}"); t = _paste()
            if not t.strip(): p.print_help(); return 0
            b = p.parse_args(["render"]); f = pathlib.Path("out")/time.strftime("pasted-%Y%m%d-%H%M%S.cine"); f.parent.mkdir(exist_ok=True); f.write_text(t, encoding="utf-8"); print(f"  saved as {f}"); _make(b, t, f.name, os.getcwd())
        elif a.cmd in ("render", "preview", "board"):
            t, src, base = (sys.stdin.read(), "standard input", os.getcwd()) if a.file == "-" else (_paste(), "pasted code", os.getcwd()) if a.file is None else _read(a.file); _make(a, t, src, base, "preview" if a.cmd == "preview" else None, a.cmd == "board")
        elif a.cmd == "check":
            from . import plan; t, src, base = _read(a.file); f = plan.plan(t, src, base, tts=False); tot = 0
            for x in f.shots: c = x["spec"]["cam"]; print(f"{int(x['id']):4d}  {int(tot//60)}:{tot%60:04.1f}  {x['spec']['dur']:5.1f}s  {x['env']:<10s} {c['kind']} {' '.join(c['on'])}"); tot += x["spec"]["dur"]
            print(f"{f.movie['title']}: {len(f.shots)} shots, about {int(tot//60)}m{int(tot%60):02d}s")
        elif a.cmd == "import": from . import fountain; fountain.main(a.file, a.out, a.title)
        elif a.cmd == "doctor": doctor()
        elif a.cmd == "list": listing(a.what)
        elif a.cmd == "join": from . import ff; from .config import ensure; ensure(); ff.join_films(a.files, a.out); print(f"wrote {a.out}")
        elif a.cmd == "clean":
            from .engine import _rm; _rm(WORK); a.all and _rm(CACHE); print("done")
    except SceneError as e: print(f"\n{e}", file=sys.stderr); return 2
    except KeyboardInterrupt: print("\nstopped. Run the same command to continue where it left off."); return 130
    except Exception as e:
        if os.environ.get("CINE_DEBUG"): raise
        print(f"\nerror: {e}", file=sys.stderr); return 1
    return 0
