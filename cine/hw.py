"""Hardware detection and automatic settings. Same code on Windows, Linux and macOS."""
import importlib.util, json, os, platform, shutil, subprocess, sys, time
from .config import CACHE, HOME, PRESETS, ROOT
WORKER = ROOT/"cine"/"blender"/"worker.py"

def blender():
    """command that runs a Python file inside Blender: CINE_BLENDER, else the bpy module of this environment, else an installed Blender"""
    c = os.environ.get("CINE_BLENDER")
    if not c and importlib.util.find_spec("bpy"): return [sys.executable, "-u"], "bpy module"
    c = c or shutil.which("blender")
    if not c and os.name == "nt":
        import glob; g = sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe")); c = g[-1] if g else None
    if not c and sys.platform == "darwin" and os.path.exists("/Applications/Blender.app/Contents/MacOS/Blender"): c = "/Applications/Blender.app/Contents/MacOS/Blender"
    if not c: raise RuntimeError("Blender was not found. Run the install script again, or set CINE_BLENDER to your blender executable (4.2 or newer).")
    return [c, "-b", "--factory-startup", "--python-exit-code", "3", "-P"], c

def env():
    e = dict(os.environ, BLENDER_USER_RESOURCES=os.fspath(HOME/"blender"), PYTHONIOENCODING="utf-8", PYTHONUTF8="1", CINE_HOME=os.fspath(HOME)); e.setdefault("LIBGL_ALWAYS_SOFTWARE", "0") if False else None; (HOME/"blender").mkdir(parents=True, exist_ok=True); return e
def command(*a): b, _ = blender(); return [*b, os.fspath(WORKER), "--", *map(str, a)]

def _nvidia():
    x = shutil.which("nvidia-smi")
    if not x: return []
    try: r = subprocess.run([x, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15)
    except Exception: return []
    o = []
    for l in r.stdout.splitlines() if r.returncode == 0 else []:
        p = [q.strip() for q in l.split(",")]
        try: o.append(dict(name=p[0], total=float(p[1]), free=float(p[2])))
        except (ValueError, IndexError): pass
    return o

def ram():
    """(total, available) in MB; container limits are honoured"""
    import psutil; v = psutil.virtual_memory(); t, a = v.total/1e6, v.available/1e6
    try:
        m = open("/sys/fs/cgroup/memory.max").read().strip()
        if m != "max": u = int(open("/sys/fs/cgroup/memory.current").read()); t = min(t, int(m)/1e6); a = min(a, (int(m)-u)/1e6+_cachemb())
    except (OSError, ValueError): pass
    return t, a
def _cachemb():
    try: return next(int(l.split()[1]) for l in open("/sys/fs/cgroup/memory.stat") if l.startswith("inactive_file"))/1e6
    except Exception: return 0
def cores():
    try: n = len(os.sched_getaffinity(0))
    except AttributeError: n = os.cpu_count() or 2
    try:
        q, p = open("/sys/fs/cgroup/cpu.max").read().split()
        if q != "max": n = min(n, max(1, round(int(q)/int(p))))
    except (OSError, ValueError): pass
    return n

def detect(fresh=False):
    f = CACHE/"hw.json"; b, name = blender(); nv = _nvidia(); sig = [name, sys.version, [g["name"] for g in nv], platform.node(), 3]
    if not fresh and f.exists():
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["sig"] == sig and time.time()-d["time"] < 86400*7: return d
        except (ValueError, KeyError): pass
    r = subprocess.run(command("probe", "auto", "eevee"), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env(), timeout=600); p = next((json.loads(l[2:]) for l in r.stdout.splitlines() if l.startswith("@@") and '"probe"' in l), None)
    if p is None:      # the OpenGL/Vulkan probe can take the process down on machines without a display driver
        r = subprocess.run(command("probe", "auto"), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env(), timeout=600); p = next((json.loads(l[2:]) for l in r.stdout.splitlines() if l.startswith("@@") and '"probe"' in l), None)
    if p is None: raise RuntimeError("Blender does not start:\n"+(r.stderr or r.stdout)[-1500:])
    ee = p.get("eevee") or ""; soft = any(w in ee.lower() for w in ("llvmpipe", "software", "swrast", "softpipe", "lavapipe", "basic render")); d = dict(sig=sig, time=time.time(), blender=p["blender"], via=name, backend=p["backend"], devices=p["devices"], eevee=ee, eevee_hw=bool(ee) and not soft and not ee.startswith("unavailable"), eevee_ok=bool(ee) and not ee.startswith("unavailable"), nvidia=nv, cores=cores(), ram=round(ram()[0]), os=f"{platform.system()} {platform.release()}", cpu=_cpu())
    CACHE.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(d, indent=1), encoding="utf-8"); return d
def _cpu():
    try:
        for l in open("/proc/cpuinfo"):
            if l.startswith("model name"): return l.split(":", 1)[1].strip()
    except OSError: pass
    return platform.processor() or platform.machine()

def settings(hwd, quality=None, engine="auto", device="auto", res=None, spp=None, workers=None, threads=None, step=None):
    """merge a quality preset with what this computer has"""
    gpu = hwd["backend"] != "CPU" and device != "cpu"; q = quality or ("high" if hwd["backend"] == "OPTIX" and gpu else "medium" if gpu else "low")
    S = dict(PRESETS[q], quality=q); 
    if engine in (None, "auto"): engine = "eevee" if hwd["eevee_hw"] and q in ("draft", "preview") else "cycles"
    if engine == "eevee" and not hwd["eevee_ok"]: engine = "cycles"
    S["engine"] = engine; S["device"] = device; S["spp"] = int(spp or S["spp"][0 if engine == "cycles" else 1])
    if res: S["res"] = tuple(res)
    if step: S["step"] = int(step)
    S["res"] = [int(v)//2*2 for v in S["res"]]; tot, av = ram(); n = hwd["cores"]; px = S["res"][0]*S["res"][1]/1e6; need = 1500+500*px+(700 if S["tex"] >= 2048 else 0); S["need_mb"] = round(need); fit = max(1, int((av-900)/need))
    if engine == "eevee" and hwd["eevee_hw"]: w = min(2, max(1, n//4))
    elif gpu and engine == "cycles":
        g = max(1, len(hwd["devices"])); vr = min([x["free"] for x in hwd["nvidia"]] or [6000]); per = 1 if vr < 9000+1500*px or n < 6 else 2; w = g*per; S["gpus"] = g; S["need_vram"] = round(2500+900*px)
    else: w = max(1, round(n/ (2 if px < .7 else 4 if px < 1.5 else 8)))
    S["workers"] = max(1, int(workers)) if workers else max(1, min(w, fit)); S["threads"] = int(threads) if threads else max(1, n//S["workers"]) if not gpu else 0; S["rss_limit"] = max(3500, min(14000, .55*tot/S["workers"])); return S
