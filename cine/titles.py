"""Title cards and flash overlays as transparent PNGs (Pillow's bundled font: identical on every platform)."""
import hashlib, json, os
from .config import CACHE
def _font(px):
    from PIL import ImageFont
    f = os.environ.get("CINE_FONT"); return ImageFont.truetype(f, px) if f else ImageFont.load_default(px)
def _wrap(d, t, f, w):
    o = []
    for l in t.split("\n"):
        c = ""
        for k in l.split(" "):
            if c and d.textlength(c+" "+k, font=f) > w: o.append(c); c = k
            else: c = (c+" "+k).strip()
        o.append(c)
    return o
def render(t, w, h):
    from PIL import Image, ImageDraw, ImageFilter
    p = CACHE/"titles"/(hashlib.sha1(json.dumps([4, t, w, h], sort_keys=True).encode()).hexdigest()[:16]+".png")
    if p.exists(): return p
    p.parent.mkdir(parents=True, exist_ok=True); st = t["style"]; im = Image.new("RGBA", (w, h), (0, 0, 0, 255) if st in ("card", "credits") else (0, 0, 0, 0)); d = ImageDraw.Draw(im); px = max(10, int(h*(1.8 if st == "card" and len(t["text"]) <= 40 else 1)*dict(super=.050, card=.066, big=.13, lower=.042, credits=.040)[st])); f = _font(px); col = _col(t.get("color") or "#fff6e6")
    L = _wrap(d, t["text"], f, w*.84); lh = px*1.32; H = lh*len(L); y = dict(super=h*.86-H, card=h*.5-H/2, big=h*.5-H/2, lower=h*.84-H/2, credits=h*.5-H/2)[st]; pos = [((w-d.textlength(l, font=f))/2 if st != "lower" else w*.07, y+i*lh) for i, l in enumerate(L)]
    if st not in ("card", "credits"):
        s = Image.new("RGBA", (w, h), (0, 0, 0, 0)); q = ImageDraw.Draw(s); [q.text((x, z+px*.05), l, font=f, fill=(0, 0, 0, 230)) for (x, z), l in zip(pos, L)]; im.alpha_composite(s.filter(ImageFilter.GaussianBlur(px*.16))); d = ImageDraw.Draw(im)
    [d.text(q, l, font=f, fill=col) for q, l in zip(pos, L)]
    if st == "lower": d.rectangle((w*.07, y+H+px*.25, w*.07+max(d.textlength(l, font=f) for l in L), y+H+px*.32), fill=col)
    tmp = p.with_name(f"{os.getpid()}{p.name}"); im.save(tmp); os.replace(tmp, p); return p
def _col(c):
    from PIL import ImageColor
    try: return ImageColor.getrgb(c)
    except ValueError: return (255, 246, 230)
def solid(c, w, h): return render(dict(text="", style="card", solid=c), w, h) if c == "black" else _solid(c, w, h)
def _solid(c, w, h):
    from PIL import Image
    p = CACHE/"titles"/f"solid_{hashlib.sha1(c.encode()).hexdigest()[:8]}_{w}x{h}.png"; p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists(): t = p.with_name(f"{os.getpid()}{p.name}"); Image.new("RGBA", (w, h), (*_col(c)[:3], 255)).save(t); os.replace(t, p)
    return p
def overlays(post, w, h, dur):
    """-> [(png, start, end, fade in, fade out)]"""
    o = [(render(t, w, h), t["t0"], dur+1 if t["style"] in ("card", "credits") and t["t0"]+t["dur"] > dur-1.3 else min(dur, t["t0"]+t["dur"]), .0 if t["style"] in ("card", "credits") and t["t0"] <= .3 else .35, .35) for t in post["titles"]]
    for k, t, d, c in post["fades"]:
        if k in ("whiteout", "white", "black"): o.append((_solid(c if k != "black" else "black", w, h), t, dur+1, d, 0))
        else: o.append((_solid(c, w, h), t, t+d, min(.06, d/4), d*.85))
    return o
