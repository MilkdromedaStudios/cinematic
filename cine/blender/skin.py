"""Lifelike skin: colour, oiliness and pore maps baked once per person, so close-ups cost no more to render than plain textures.
Places are given in the UV layout that every MakeHuman skin shares (x to the right, y down; the face lies on its side)."""
import hashlib, json, os
import numpy as np
from cine.config import CACHE
REV = 4
MID = .5155; EYES = ((.839, .480), (.839, .551)); LIPS = (.911, MID)

def _blur(a, s):
    h, w = a.shape; fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.rfftfreq(w)[None]; return np.fft.irfft2(np.fft.rfft2(a)*np.exp(-2*(np.pi*s)**2*(fx*fx+fy*fy)), s=(h, w))
def _grain(r, n, s): x = _blur(r.normal(size=(n, n)), s); return x/(x.std()+1e-9)

def bake(src, tint, age, female, freckles=0.0, stubble=0.0, blush=1.0, seed=0, size=2048, dark=False):
    """-> (colour map, detail map: red = roughness, green = height)"""
    k = hashlib.sha1(json.dumps([REV, os.path.basename(str(src)), tint, age, female, freckles, stubble, blush, seed, size, dark]).encode()).hexdigest()[:14]; d = CACHE/"tex"; d.mkdir(parents=True, exist_ok=True); A, B = d/f"skin_{k}.jpg", d/f"skin_{k}_d.jpg"
    if A.exists() and B.exists(): return os.fspath(A), os.fspath(B)
    from PIL import Image, ImageDraw, ImageFilter
    with Image.open(src) as im: c = np.asarray(im.convert("RGB").resize((size, size), Image.LANCZOS), float)/255
    n = size; r = np.random.default_rng(seed); y, x = np.mgrid[0:n, 0:n]/n; blob = lambda cx, cy, sx, sy=None: np.exp(-((x-cx)/sx)**2-((y-cy)/(sy or sx))**2); head = 1/(1+np.exp(-(x-.655)*160))*((y > .17) & (y < .85))
    lum = c@np.array((.3, .59, .11)); fine = lum-_blur(lum, n/300); out = c.copy()
    # lips: take most of the lipstick out, keep their own hue
    red = c[..., 0]-c[..., 1]; area = blob(*LIPS, .034, .050); base = float(np.median(red[(blob(.90, .42, .02) > .5)])); lip = np.clip((red-base-.05)/.12, 0, 1)*np.clip(area*2.2, 0, 1); lip = _blur(lip, n/900).clip(0, 1); skin = np.array([np.median(c[..., i][blob(.90, .42, .03) > .5]) for i in range(3)])
    calm = .42 if female and age >= 16 else .60; tone = c*(1-calm)+(skin*np.array((.90, .74, .73)))*calm+(fine*.6)[..., None]; out = out*(1-lip[..., None])+tone*lip[..., None]
    # blood under the skin
    cheeks = blob(.888, MID-.068, .030, .034)+blob(.888, MID+.068, .030, .034); nose = blob(.882, MID, .016, .022); ears = blob(.845, .372, .024, .03)+blob(.845, .657, .024, .03); chin = blob(.948, MID, .02, .03); fl = (.9*cheeks+.9*nose+1.1*ears+.45*chin)*(.75+.25*_grain(r, n, n/90)).clip(0, 1.6)*blush*(.5 if dark else 1)*(1.15 if age < 14 else 1); out *= 1-fl[..., None]*np.array((-.012, .085, .075))
    tired = (blob(.856, EYES[0][1], .010, .026)+blob(.856, EYES[1][1], .010, .026))*(.10+.75*min(1, age/60)); out *= 1-tired[..., None]*np.array((.055, .085, .055))
    sock = blob(EYES[0][0], EYES[0][1], .016, .030)+blob(EYES[1][0], EYES[1][1], .016, .030); dk = np.clip(1.0-lum/np.maximum(_blur(lum, n/28), .05), 0, .5)*sock*.6; out *= 1+dk[..., None]      # the photographed lids carry shadow of their own
    # uneven pigment at several sizes
    mott = (.011*_grain(r, n, n/45)+.010*_grain(r, n, n/160)+.012*_grain(r, n, n/700))*(1+.6*min(1, age/60)); hue = .008*_grain(r, n, n/110); out *= 1+mott[..., None]+hue[..., None]*np.array((.4, -1, -.8))
    if stubble:
        beard = np.clip(1.25*(blob(.955, MID, .046, .13)+.8*blob(.915, MID, .040, .070)+.7*blob(.925, MID-.12, .03, .06)+.7*blob(.925, MID+.12, .03, .06)), 0, 1)*(1-lip); dots = np.clip(_grain(r, n, .75)-.75, 0, 2)/1.6; w = beard*stubble; out = out*(1-w[..., None]*np.array((.17, .13, .09)))*(1-(w*dots*.55)[..., None])
    im = Image.fromarray((out.clip(0, 1)*255).astype("u1")); lay = Image.new("L", (n, n), 0); dr = ImageDraw.Draw(lay)
    if freckles:
        for _ in range(int(900*freckles)):
            cx, cy = (r.normal(.874, .022), r.normal(MID, .058)) if r.random() < .8 else (r.uniform(.76, .95), r.uniform(.40, .63)); q = r.uniform(.45, 1.35)*n/2048
            if (area[min(n-1, int(cy*n)), min(n-1, int(cx*n))]) < .45: dr.ellipse((cx*n-q, cy*n-q*r.uniform(.7, 1.2), cx*n+q, cy*n+q), fill=int(r.uniform(45, 150)))
    for _ in range(int(r.integers(2, 6)+age/14)): cx, cy = r.uniform(.72, .97), r.uniform(.36, .67); q = r.uniform(.8, 1.7)*n/2048; dr.ellipse((cx*n-q, cy*n-q, cx*n+q, cy*n+q), fill=int(r.uniform(90, 190)))
    f = np.asarray(lay.filter(ImageFilter.GaussianBlur(.75*n/2048)), float)/255; out = np.asarray(im, float)/255; out *= 1-f[..., None]*np.array((.36, .52, .62)); t = np.array(tint); out = np.where(out <= .04045, out/12.92, ((out+.055)/1.055)**2.4)*t; out = np.where(out <= .0031308, out*12.92, 1.055*np.clip(out, 1e-9, None)**(1/2.4)-.055)
    # oil sits on the forehead, nose and chin; lips are moist; the rest is drier and grainy
    oil = np.clip(blob(.795, MID, .035, .075)+1.2*nose+.6*blob(.868, MID, .03, .012)+.5*chin, 0, 1); rough = .53-.13*oil*(.6 if age < 13 else 1)-.17*lip+.035*_grain(r, n, n/500)+.02*_grain(r, n, n/120)+.03*min(1, age/70); pore = np.clip(_grain(r, n, .9)-.9, 0, 2)*(.6+.8*np.clip(cheeks+nose, 0, 1))*(.45 if age < 14 else 1)
    height = .5+2.2*fine*(1-.4*lip)*(1.35 if age > 45 else 1)-.030*pore*(1-lip)*head+.012*_grain(r, n, 1.6)-.05*lip*np.abs(_grain(r, n, 1.4))*.5
    for p, a in ((A, out), (B, np.stack((rough, height, np.zeros_like(rough)), -1))): q = p.with_name(f"{os.getpid()}{p.name}"); Image.fromarray((a.clip(0, 1)*255).round().astype("u1")).save(q, quality=95, subsampling=0); os.replace(q, p)
    return os.fspath(A), os.fspath(B)
