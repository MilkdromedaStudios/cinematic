"""Works out which downloads a film needs by reading the set/prop builders' source, then fetches only those."""
import ast, functools, json, pathlib
from . import dl
HERE = pathlib.Path(__file__).parent/"blender"

@functools.lru_cache
def _tree(f): t = ast.parse((HERE/f).read_text(encoding="utf-8")); return {n.name: n for n in t.body if isinstance(n, ast.FunctionDef)}, t
@functools.lru_cache
def short(): return {k.arg: k.value.value for n in _tree("props.py")[1].body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PH" for k in n.value.keywords}
@functools.lru_cache
def alias(): return {k.arg: k.value.value for n in _tree("props.py")[1].body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "ALIAS" for k in n.value.keywords}
@functools.lru_cache
def skies(): return {k.arg: k.value.elts[0].value for n in _tree("envs.py")[1].body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SKY" for k in n.value.keywords}
def _strs(n): return {c.value for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
def _uses(f, name, seen):
    fs, _ = _tree(f); out = set()
    if name not in fs or name in seen: return out
    seen.add(name)
    for n in ast.walk(fs[name]):
        if isinstance(n, ast.Call):
            c = getattr(n.func, "id", getattr(n.func, "attr", ""))
            if c in ("model", "plant", "_src") and n.args: out |= {(s, "model") for s in _strs(n.args[0])}
            elif c == "surf" and n.args: out |= {(s, "tex") for s in _strs(n.args[0])}
            if c == "extra_props" and n.args: out |= set().union(*[prop(s) for e in ast.walk(n.args[0]) if isinstance(e, ast.Tuple) and e.elts and isinstance(e.elts[0], ast.Constant) and isinstance(e.elts[0].value, str) for s in [e.elts[0].value]] or [set()])
        if isinstance(n, ast.Name) and n.id in fs: out |= _uses(f, n.id, seen)
        if isinstance(n, (ast.For, ast.comprehension)) and isinstance(n.iter, (ast.Tuple, ast.List)): # for a, ... in (("asset", ...), ...): model(a, ...)
            out |= {(s, "loop") for s in _strs(n.iter) if "_" in s}
    return out
def prop(kind):
    kind = alias().get(kind, kind)
    if kind.startswith("ph:"): return {(kind[3:], "model")}
    if kind in short(): return {(short()[kind], "model")}
    return _uses("props.py", kind, set())
def _env(env, tod):
    u = _uses("envs.py", env, set()); from .sets import SETS
    if not SETS[env]["inside"] and env != "space": u |= {(skies().get({"noon": "day", "afternoon": "day", "sunset": "evening", "midnight": "night", "later": "day"}.get(tod, tod), skies()["day"]), "hdri")}
    return u
def needs(shots, tex=1024):
    """-> [(asset, kind, resolution)]"""
    u = set()
    for s in shots:
        u |= _env(s["set"]["env"], s["set"]["tod"])
        for p in s["props"].values(): u |= prop(p["kind"])
    known = {a for a, k in u if k != "loop"}; r = "2k" if tex >= 2048 else "1k"; out = set()
    for a, k in u:
        if k == "hdri": out.add((a, k, "2k"))
        elif k in ("model", "tex"): out.add((a, k, r))
    return out, {a for a, k in u if k == "loop"}-known
FABRIC = ("cotton_jersey", "denim_fabric", "poly_wool_herringbone")      # weave of the clothes
PACKS = ("system", "shirts01", "pants01", "hair01", "glasses01", "suits01", "faceunits01", "visemes01")
def fetch(shots, tex, chars=True):
    if chars:
        dl.mpfb(); import concurrent.futures as cf
        with cf.ThreadPoolExecutor(3) as ex: list(ex.map(dl.pack, PACKS))
    n, loose = needs(shots, tex)
    if chars: n |= {(a, "tex", "1k") for a in FABRIC}
    return dl.many([x for x in n if x[0]])
