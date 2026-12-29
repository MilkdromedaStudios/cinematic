"""Asset downloads: pinned, resumable, parallel, atomic. Everything fetched is CC0 except the MPFB
character builder (GPLv3) and the Kokoro voice model (Apache-2.0); see README > Licences."""
import concurrent.futures as cf, json, os, shutil, sys, threading, time, urllib.request, zipfile
from .config import ASSETS
UA = {"User-Agent": "cine-engine/1.0"}
MPFB_REV = "30c159e4632ce72a6c0c6ec9650987cf432608cc"
MH = ["https://files.makehumancommunity.org", "https://files2.makehumancommunity.org", "https://files1.makehumancommunity.org"]
PACKS = {p: f"/asset_packs/{q}/{q}_cc0.zip" for p, q in dict(system="makehuman_system_assets", shirts01="shirts01", pants01="pants01", hair01="hair01",
         glasses01="glasses01", suits01="suits01").items()}
PACKS.update(faceunits01="/functional/faceunits01.zip", visemes01="/functional/visemes01.zip")
KOKORO = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped/resolve/dd4401a9add81ac692d20e240d22ec9dda82cc29"
_lock = threading.Lock()

def _open(url, hdr=None, timeout=60): return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(hdr or {})}), timeout=timeout)

def fetch(urls, dst, label=None, parts=6):
    """download to dst; splits big files into ranges, resumes each range, retries across mirrors"""
    dst = os.fspath(dst)
    if os.path.exists(dst): return dst
    urls = [urls] if isinstance(urls, str) else list(urls); os.makedirs(os.path.dirname(dst), exist_ok=True)
    size, ranged, err = None, False, None
    for u in urls:
        try:
            with _open(u, {"Range": "bytes=0-0"}) as r:
                cr = r.headers.get("Content-Range"); ranged = r.status == 206 and cr
                size = int(cr.rsplit("/", 1)[1]) if ranged else int(r.headers.get("Content-Length") or 0) or None
            urls = [u] + [x for x in urls if x != u]; break
        except Exception as e: err = e
    else: raise RuntimeError(f"cannot reach {urls[0]}: {err}")
    if label: print(f"  downloading {label}" + (f" ({size/1e6:.0f} MB)" if size and size > 2e6 else ""), flush=True)
    n = parts if ranged and size and size > 8e6 else 1; step = ((size or 0)+n-1)//n
    def part(i):
        p = f"{dst}.part{i}of{n}"; a = i*step; b = min(size, a+step)-1 if size else None
        for k in range(10):
            have = os.path.getsize(p) if os.path.exists(p) else 0
            if b is not None and have >= b-a+1: return p
            if not ranged and have: os.remove(p); have = 0
            try:
                with _open(urls[k % len(urls)], {"Range": f"bytes={a+have}-{b}"} if ranged else {}) as r, open(p, "ab") as f:
                    shutil.copyfileobj(r, f, 1 << 18)
                if b is None: return p
            except Exception as e:
                last = e; time.sleep(min(8, 1+k))
        raise RuntimeError(f"download failed: {urls[0]}")
    with cf.ThreadPoolExecutor(n) as ex: ps = list(ex.map(part, range(n)))
    tmp = dst+".tmp"
    with open(tmp, "wb") as o:
        for p in ps:
            with open(p, "rb") as f: shutil.copyfileobj(f, o, 1 << 20)
    if size and os.path.getsize(tmp) != size: os.remove(tmp); [os.remove(p) for p in ps]; raise RuntimeError(f"size mismatch: {urls[0]}")
    os.replace(tmp, dst); [os.remove(p) for p in ps]; return dst

def _unzip(z, dst, keep=None):
    with zipfile.ZipFile(z) as f:
        for m in f.infolist():
            if keep and not keep(m.filename): continue
            f.extract(m, dst)
    os.remove(z)

def pack(name):
    mark = ASSETS/"mh"/f".{name}.ok"
    if mark.exists(): return
    z = fetch([m+PACKS[name] for m in MH], ASSETS/"dl"/f"{name}.zip", f"character pack '{name}'")
    _unzip(z, ASSETS/"mh", lambda n: "genital" not in n.lower()); mark.write_text("ok")

def mpfb():
    d = ASSETS/"ext"/"mpfb"
    if (d/"__init__.py").exists(): return d
    z = fetch(f"https://codeload.github.com/makehumancommunity/mpfb2/zip/{MPFB_REV}", ASSETS/"dl"/"mpfb.zip", "MPFB character builder")
    t = ASSETS/"dl"/"mpfb_x"; shutil.rmtree(t, ignore_errors=True)
    _unzip(z, t, lambda n: "/src/mpfb/" in n and (n.endswith(".py") or "genital" not in n.lower()))
    src = next(t.glob("*/src/mpfb")); d.parent.mkdir(parents=True, exist_ok=True); shutil.move(os.fspath(src), os.fspath(d)); shutil.rmtree(t, ignore_errors=True); return d

def voice(*names):
    d = ASSETS/"voice"
    fetch(KOKORO+"/onnx/model_quantized.onnx", d/"model.onnx", "voice model"); fetch(KOKORO+"/tokenizer.json", d/"tokenizer.json")
    for n in names: fetch(f"{KOKORO}/voices/{n}.bin", d/f"{n}.bin", f"voice {n}")
    return d

def polyhaven(asset, kind, res="1k"):
    """kind: model|tex|hdri. Returns local folder/file. Skips silently if already present."""
    d = ASSETS/"ph"/f"{asset}_{res}"; ok = d/(".ok2" if kind == "tex" else ".ok")
    if ok.exists(): return d
    with _open(f"https://api.polyhaven.com/files/{asset}") as r: f = json.load(r)
    jobs = []
    if kind == "hdri": jobs = [(f["hdri"][res]["hdr"]["url"], d/f"{asset}.hdr")]
    elif kind == "tex":
        for k, o in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough"), ("Displacement", "disp")):
            if k in f: jobs.append((f[k][res if res in f[k] else sorted(f[k])[0]]["jpg"]["url"], d/f"{o}.jpg"))
    else:
        b = f["blend"][res if res in f["blend"] else sorted(f["blend"])[0]]["blend"]; jobs = [(b["url"], d/f"{asset}.blend")]+[(v["url"], d/k) for k, v in b["include"].items()]
    print(f"  downloading {kind} {asset}", flush=True)
    with cf.ThreadPoolExecutor(6) as ex: list(ex.map(lambda j: fetch(j[0], j[1], parts=1), jobs))
    ok.write_text("ok"); return d

def many(reqs):
    """reqs: iterable of (asset, kind, res); failures are reported, not fatal (sets fall back to plain materials)"""
    reqs = sorted(set(reqs)); bad = []
    def one(r):
        try: polyhaven(*r)
        except Exception as e: bad.append(r[0]); print(f"  ! could not fetch {r[0]}: {e}", file=sys.stderr)
    with cf.ThreadPoolExecutor(4) as ex: list(ex.map(one, reqs))
    return bad
