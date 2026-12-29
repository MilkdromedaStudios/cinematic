"""Sound: procedural effects, ambiences and score, mixed in short blocks so a two-hour film needs the same RAM as a clip."""
import hashlib, math, os, wave
import numpy as np
from .config import CACHE
SR = 48000; T2 = 2*np.pi
REV = 3
def _k(d): return int(round(d*SR))
def _t(d): return np.arange(_k(d))/SR
def _n(d, seed=0): return np.random.default_rng(seed).standard_normal(_k(d))
def bp(x, lo, hi, o=2):
    n = 1 << int(np.ceil(np.log2(len(x)+4096))); f = np.fft.rfftfreq(n, 1/SR); H = 1/np.sqrt(1+(lo/np.maximum(f, 1e-2))**(2*o))/np.sqrt(1+(f/hi)**(2*o)); return np.fft.irfft(np.fft.rfft(x, n)*H, n)[:len(x)]
def dec(t, k): return np.exp(-t*k)
def norm(x, p=.8): return x/(np.abs(x).max()+1e-9)*p
def modes(d, f, k, a=None, seed=0): t = _t(d); return sum((1 if a is None else a[i])*np.sin(T2*q*t+i)*dec(t, k[i] if hasattr(k, "__len__") else k*(1+.25*i)) for i, q in enumerate(f))
def fadeio(x, a=.01, b=.05): n, m = min(len(x)//2, int(a*SR)), min(len(x)//2, int(b*SR)); x = x.copy(); x[:n] *= np.linspace(0, 1, n); m and x.__setitem__(slice(-m, None), x[-m:]*np.linspace(1, 0, m)); return x
def sweep(f0, f1, d, p=1): t = _t(d); f = f0*(f1/f0)**((t/d)**p); return np.sin(T2*np.cumsum(f)/SR)

SFX = {
    "whoosh": lambda d: norm(bp(_n(.7, 1), 300, 2600)*np.sin(np.pi*_t(.7)/.7)**2, .5), "thud": lambda d: norm(np.sin(T2*(70*_t(.4)-60*_t(.4)**2))*dec(_t(.4), 13)+.4*bp(_n(.4, 2), 60, 900)*dec(_t(.4), 32), .8),
    "boom": lambda d: norm(bp(_n(3.6, 3), 22, 260)*dec(_t(3.6), 1.4)*2+sweep(90, 24, 3.6, .4)*dec(_t(3.6), 1.8)+.5*bp(_n(3.6, 4), 300, 5000)*dec(_t(3.6), 7), .95), "tick": lambda d: norm(modes(.09, [2400, 4100, 6700], 90)+.3*bp(_n(.09, 5), 2000, 9000)*dec(_t(.09), 220), .3),
    "ticks": lambda d: _ticks(d or 4), "hum": lambda d: fadeio(norm((np.sin(T2*58*_t(d or 4))+.5*np.sin(T2*116.4*_t(d or 4))+.25*np.sin(T2*174.9*_t(d or 4)))*(1+.25*np.sin(T2*.7*_t(d or 4))), .35), .6, .8), "beep": lambda d: fadeio(.3*np.sin(T2*988*_t(.18)), .005, .02),
    "alarm": lambda d: norm(sum(_place((np.sign(np.sin(T2*1980*_t(.07)))*.4+np.sin(T2*2640*_t(.07))), k//4*.6+(k % 4)*.11, d or 2.4) for k in range(int((d or 2.4)/.6)*4)), .3),
    "bell": lambda d: norm(modes(1.6, [820, 1640, 2230, 3010, 4400], 3)*(.55+.45*np.sign(np.sin(T2*21*_t(1.6)))), .45), "chime": lambda d: norm(_place(modes(2.8, [659, 1318, 1977, 2960], 1.7), 0, 2.8)+_place(modes(2.3, [880, 1760, 2640], 1.9), .5, 2.8), .4), "door": lambda d: norm(_place(bp(_n(.2, 6), 120, 1800)*dec(_t(.2), 26), 0, .9)+_place(np.sin(T2*82*_t(.35))*dec(_t(.35), 15)*1.6, .42, .9)+_place(modes(.1, [1900, 3100], 60)*.5, .40, .9), .6),
    "creak": lambda d: norm(bp(np.sign(sweep(48, 86, .9))*_t(.9), 400, 2600)*np.sin(np.pi*_t(.9)/.9), .25), "click": lambda d: norm(modes(.05, [1700, 3300], 120), .4), "lever": lambda d: norm(_place(modes(.25, [410, 1230, 2720], 24), .30, 1.0)+_place(bp(_n(.3, 7), 500, 2500)*np.sin(np.pi*_t(.3)/.3)*.25, 0, 1.0)+_place(np.sin(T2*66*_t(.5))*dec(_t(.5), 9), .30, 1.0), .75),
    "clatter": lambda d: norm(sum(_place(modes(.2, [600+130*k, 1500+190*k, 3300], 26)*(.8**k), .02+.12*k-.008*k*k, 1.4) for k in range(7)), .6), "crash": lambda d: norm(bp(_n(1.8, 8), 500, 9000)*dec(_t(1.8), 4)+sum(_place(modes(.5, [r, r*1.7, r*2.9], 9), .03*i, 1.8) for i, r in enumerate((700, 1130, 1720, 2300, 2900, 3700))), .8),
    "glass": lambda d: norm(sum(_place(modes(.5, [r, r*1.52, r*2.3], 13)*.6, .035*i**1.3, 1.6) for i, r in enumerate((2500, 3100, 3900, 2800, 4700, 5200, 3600, 4300, 6100)))+bp(_n(1.6, 9), 3000, 12000)*dec(_t(1.6), 12), .6), "splat": lambda d: norm(bp(_n(1.6, 10), 90, 1400)*(dec(_t(1.6), 5)+.25*np.abs(np.sin(T2*7*_t(1.6)))*dec(_t(1.6), 2))+.8*sweep(170, 48, 1.6, .3)*dec(_t(1.6), 8), .8),
    "zap": lambda d: norm(bp(_n(.6, 11)*(_n(.6, 12) > .9), 900, 9000)*dec(_t(.6), 5), .5), "crackle": lambda d: norm(bp(_n(d or 2, 13)*(np.random.default_rng(14).random(_k(d or 2)) > .9985)*8, 700, 9000), .5), "fire": lambda d: fadeio(norm(bp(_n(d or 6, 15), 60, 700)*.5+bp(_n(d or 6, 16)*(np.random.default_rng(17).random(_k(d or 6)) > .9992)*30, 700, 8000), .4), .4, .6),
    "roar": lambda d: norm(bp(_n(d or 2, 18), 40, 900)*(_t(d or 2)/(d or 2))**1.6+.5*bp(_n(d or 2, 19), 900, 6000)*(_t(d or 2)/(d or 2))**3, .85), "thunder": lambda d: norm(bp(_n(4.5, 20), 25, 320)*dec(_t(4.5), .9)*(1+.8*np.sin(T2*1.7*_t(4.5))), .8), "rain": lambda d: fadeio(norm(bp(_n(d or 8, 21), 700, 9000, 1), .2), .5, .6), "shimmer": lambda d: fadeio(norm(sum(np.sin(T2*f*_t(d or 3)+i)*(1+np.sin(T2*(.9+.23*i)*_t(d or 3)))*.5 for i, f in enumerate((1318, 1661, 1976, 2637, 3322))), .22), .3, .9),
    "powerup": lambda d: norm(sweep(70, 520, 1.8, 1.3)*(_t(1.8)/1.8)+.4*sweep(140, 1040, 1.8, 1.3)*(_t(1.8)/1.8), .5), "powerdown": lambda d: norm(sweep(420, 42, 1.6, .7)*dec(_t(1.6), 1.2), .5), "reset": lambda d: norm(sweep(60, 1900, 2.2, 2)*(_t(2.2)/2.2)**2*.6+bp(_n(2.2, 22), 500, 7000)*(_t(2.2)/2.2)**4, .8), "applause": lambda d: _applause(d or 5), "claps": lambda d: _applause(1.8, 1), "clap1": lambda d: norm(bp(_n(.18, 23), 700, 4200)*dec(_t(.18), 42), .7), "tap": lambda d: norm(bp(_n(.1, 24), 200, 1700)*dec(_t(.1), 60), .5), "cloth": lambda d: norm(bp(_n(.35, 25), 400, 4200)*np.sin(np.pi*_t(.35)/.35)**2, .25), "paper": lambda d: norm(bp(_n(.6, 26)*(np.abs(np.sin(T2*5*_t(.6)))**3), 1600, 9000), .25), "scribble": lambda d: norm(bp(_n(d or 1.5, 27)*(.3+np.abs(np.sin(T2*6.2*_t(d or 1.5)))), 2200, 7600), .10),
    "heartbeat": lambda d: norm(sum(_place(np.sin(T2*52*_t(.22))*dec(_t(.22), 17)*(1 if k % 2 == 0 else .7), k//2*.92+(k % 2)*.28, d or 3.7) for k in range(int((d or 3.7)/.92)*2)), .7), "static": lambda d: fadeio(norm(bp(_n(d or 1.2, 28), 600, 6500), .22), .01, .04), "gasp": lambda d: norm(bp(_n(.45, 29), 900, 5200)*np.sin(np.pi*_t(.45)/.45), .2), "bikebell": lambda d: norm(sum(_place(modes(.7, [2350, 4700, 6400], 6), .16*k, 1.0) for k in range(2)), .35), "water": lambda d: fadeio(norm(bp(_n(d or 3, 30), 500, 6500, 1)*(1+.3*np.sin(T2*3*_t(d or 3))), .2), .1, .2), "ding": lambda d: norm(modes(1.2, [1568, 3136, 4700], 4), .35), "buzzer": lambda d: fadeio(norm(np.sign(np.sin(T2*155*_t(.8))), .25), .01, .03), "engine": lambda d: fadeio(norm(bp(np.sign(np.sin(T2*47*_t(d or 5)+.6*np.sin(T2*3*_t(d or 5)))), 40, 600), .3), .5, 1), "sting": lambda d: norm(sum(np.sin(T2*f*_t(2.6)+.4*np.sin(T2*5.5*_t(2.6))) for f in (110, 155.6, 233, 311))*dec(_t(2.6), 1.6), .5),
}
def _place(x, at, d): o = np.zeros(_k(d)); i = _k(at); m = min(len(x), len(o)-i); m > 0 and o.__setitem__(slice(i, i+m), x[:m]); return o
def _ticks(d):
    o = np.zeros(int(d*SR)); r = np.random.default_rng(3)
    for c in range(9):
        p = r.choice([.5, .5, .4, .62, 1.0]); f = r.uniform(1500, 3600); x = modes(.05, [f, f*1.7, f*2.6], 110)*r.uniform(.15, .8); t = r.uniform(0, p); k = 0
        while t < d-.06: i = int(t*SR); o[i:i+len(x)] += x*(1 if k % 2 else .7); t += p; k += 1
    return norm(o, .22)
def _applause(d, few=0):
    r = np.random.default_rng(5); o = np.zeros(int(d*SR)+9600); 
    for q in range(5 if few else 130):
        t = r.uniform(0, .2 if few else .8); p = r.uniform(.19, .29); x = bp(_n(.08, q), r.uniform(600, 1100), r.uniform(2400, 5200))*dec(_t(.08), 60)*r.uniform(.3, 1)
        while t < d-.1: i = int(t*SR); o[i:i+len(x)] += x; t += p*r.uniform(.9, 1.1)
    return fadeio(norm(o[:int(d*SR)], .5), .25, .9)

def _loop(x, f=1.5): n = int(f*SR); a = np.linspace(0, 1, n); y = x[:-n].copy(); y[:n] = y[:n]*np.sqrt(a)+x[-n:]*np.sqrt(1-a); return y
def _birds(d, seed=1):
    r = np.random.default_rng(seed); o = np.zeros((int(d*SR), 2))
    for _ in range(int(d*1.1)):
        t = r.uniform(0, d-1.2); f = r.uniform(2300, 5200); a = r.uniform(.05, .4); pan = r.uniform(.1, .9)
        for k in range(r.integers(2, 7)):
            L = r.uniform(.05, .13); q = _t(L); x = np.sin(T2*(f*q+r.uniform(-4000, 5000)*q*q))*np.sin(np.pi*q/L)*a; i = int((t+k*r.uniform(.10, .17))*SR); m = min(len(x), len(o)-i); m > 0 and o.__setitem__(slice(i, i+m), o[i:i+m]+x[:m, None]*[1-pan, pan])
    return o
def _st(lo, hi, d, s): return np.stack([bp(_n(d, s), lo, hi, 1), bp(_n(d, s+50), lo, hi, 1)], 1)
def _swell(d, r=.13, k=.5): t = _t(d); return (1-k+k*(.5+.5*np.sin(T2*r*t+1)*np.sin(T2*r*.37*t)))[:, None]
def _crowd(d):
    r = np.random.default_rng(9); o = np.zeros((int(d*SR), 2))
    for v in range(26):
        f0 = r.choice([110, 125, 190, 215, 235, 260])*r.uniform(.9, 1.1); t = _t(d); syl = np.interp(t, np.arange(0, d+1, .19), np.clip(r.normal(.4, .6, len(np.arange(0, d+1, .19))), 0, 1)); pit = f0*(1+.10*np.interp(t, np.arange(0, d+1, .4), r.normal(0, 1, len(np.arange(0, d+1, .4))))); ph = T2*np.cumsum(pit)/SR; x = sum(np.sin(ph*h)/h for h in (1, 2, 3, 4, 5, 6, 8, 10)); x = bp(x*syl, 250, r.uniform(900, 2300), 1); p = r.uniform(0, 1); o += x[:, None]*[1-p, p]*r.uniform(.4, 1)
    return o
AMB = {
    "crowd": lambda: (_crowd(24), .055), "room": lambda: (_st(40, 340, 20, 1), .010), "hall": lambda: (_st(60, 700, 20, 3)*_swell(20), .014), "forest": lambda: (_st(250, 2400, 30, 5)*_swell(30, .11, .7)*.35+_birds(30, 2)*2.4, .05), "birds": lambda: (_st(200, 1500, 30, 7)*_swell(30, .1, .5)*.25+_birds(30, 4)*1.8, .04), "crickets": lambda: (_crickets(20), .035), "town": lambda: (_st(50, 500, 30, 11)*_swell(30, .08, .6), .025), "wind": lambda: (_st(120, 900, 30, 13)*_swell(30, .1, .85), .05), "clocks": lambda: (np.stack([_ticks(20), np.roll(_ticks(20), 4100)], 1)+_st(40, 300, 20, 15)*.004, .035), "rain": lambda: (_st(600, 9000, 20, 17), .06), "hum": lambda: (np.repeat((np.sin(T2*60*_t(20))+.4*np.sin(T2*120*_t(20)))[:, None], 2, 1)+_st(80, 600, 20, 19)*.2, .03),
}
def _crickets(d):
    t = _t(d); o = np.zeros((len(t), 2)); r = np.random.default_rng(2)
    for _ in range(9): f = r.uniform(3900, 5100); p = r.uniform(0, 1); x = np.sin(T2*f*t)*(np.sin(T2*r.uniform(24, 34)*t) > .1)*(np.sin(T2*r.uniform(.5, 1.1)*t+r.uniform(0, 6)) > -.2)*r.uniform(.2, 1); o += x[:, None]*[1-p, p]
    return bp(o[:, 0], 2500, 8000)[:, None]*[1, 0]+bp(o[:, 1], 2500, 8000)[:, None]*[0, 1]

# ---- score: chord progressions (semitones from the root), tempo, instruments
MUSIC = {
    "warm": (57, 76, [(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)], "pad piano", .8), "tender": (53, 62, [(0, 4, 7, 11), (5, 9, 12, 16), (9, 12, 16), (7, 11, 14)], "pad piano", .65), "sad": (57, 58, [(0, 3, 7), (8, 12, 15), (3, 7, 10), (10, 14, 17)], "pad piano", .7), "tense": (45, 92, [(0, 3, 7), (0, 3, 8), (0, 1, 7), (0, 3, 6)], "drone pulse", .8), "mystery": (50, 66, [(0, 3, 7, 10), (1, 5, 8), (0, 3, 7, 11), (6, 10, 13)], "pad bell drone", .75),
    "playful": (60, 118, [(0, 4, 7), (5, 9, 12), (2, 5, 9), (7, 11, 14)], "pluck bass", .8), "wonder": (52, 72, [(0, 4, 7, 11), (2, 6, 9, 14), (9, 12, 16), (5, 9, 12, 16)], "pad bell piano", .8), "triumph": (55, 100, [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)], "pad brass bass drums piano", 1), "chase": (45, 138, [(0, 3, 7), (0, 3, 7), (8, 12, 15), (10, 14, 17)], "pulse bass drums", .9), "morning": (62, 96, [(0, 4, 7), (9, 12, 16), (2, 5, 9), (7, 11, 14)], "pluck pad bass", .75), "comedy": (58, 126, [(0, 4, 7), (0, 4, 7), (5, 9, 12), (7, 10, 14)], "pluck bass", .7), "suspense": (41, 60, [(0, 1, 7), (0, 3, 6)], "drone", .8), "night": (48, 60, [(0, 7, 14), (5, 12, 16), (9, 16, 19), (7, 14, 17)], "pad bell", .7), "epic": (43, 88, [(0, 3, 7), (8, 12, 15), (3, 7, 10), (10, 14, 17)], "pad brass bass drums", 1),
}
def score(name):
    root, bpm, ch, ins, lv = MUSIC[name]; bt = 60/bpm; bar = 4*bt; reps = max(2, int(round(56/(bar*len(ch))))); D = bar*len(ch)*reps; n = int(D*SR); o = np.zeros((n, 2)); r = np.random.default_rng(int(hashlib.md5(name.encode()).hexdigest()[:6], 16)); hz = lambda m: 440*2**((m-69)/12)
    def put(x, t, pan=.5, g=1.0):
        i = int(t*SR) % n; m = min(len(x), n-i); w = np.array([math.cos(pan*1.571), math.sin(pan*1.571)])*g; o[i:i+m] += x[:m, None]*w
        if m < len(x): k = min(len(x)-m, n); o[:k] += x[m:m+k, None]*w     # tails wrap, so the cue loops seamlessly
    def pad(f, d, a=.0): t = _t(d+1.2); e = np.minimum(1, t/1.1)*np.minimum(1, (d+1.2-t)/1.2); return sum(np.sin(T2*f*k*(1+q)*t+k)/k**1.7 for k in (1, 2, 3, 4) for q in (-.0018, .0021))*e
    def piano(f, d=2.4): t = _t(d); return sum(np.sin(T2*f*k*math.sqrt(1+.0004*k*k)*t)*np.exp(-t*(1.3+.75*k))/k**1.25 for k in range(1, 8))*np.minimum(1, t/.004)
    def bell(f): t = _t(2.6); return np.sin(T2*f*t+1.6*np.exp(-t*4)*np.sin(T2*f*3.5*t))*np.exp(-t*1.9)*np.minimum(1, t/.003)
    def pluck(f): t = _t(.6); return sum(np.sin(T2*f*k*t)*np.exp(-t*(5+2.4*k))/k for k in range(1, 6))*np.minimum(1, t/.003)
    def brass(f, d): t = _t(d+.3); e = np.minimum(1, t/.12)*np.minimum(1, (d+.3-t)/.3); return sum(np.sin(T2*f*k*t+.12*np.sin(T2*5*t))*np.minimum(1, t*9/k)/k for k in range(1, 8))*e
    for b in range(len(ch)*reps):
        c = ch[b % len(ch)]; t = b*bar; hi = b >= len(ch)*reps//2
        if "pad" in ins: [put(pad(hz(root+x), bar), t, .3+.4*i/len(c), .085) for i, x in enumerate(c)]; put(pad(hz(root+c[0]-12), bar), t, .5, .10)
        if "piano" in ins:
            for s in range(4 if not hi else 8): x = c[(s*2+(b % 2)) % len(c)]+12*(1 if s % 3 else 0); r.random() < .82 and put(piano(hz(root+x+12*(hi and s % 4 == 3))), t+s*bar/(4 if not hi else 8)+r.uniform(0, .015), .42, .16*r.uniform(.6, 1))
        if "bell" in ins: [put(bell(hz(root+c[r.integers(len(c))]+24)), t+r.integers(8)*bt/2, r.uniform(.2, .8), .07) for _ in range(2)]
        if "pluck" in ins: [put(pluck(hz(root+c[[0, 2, 1, 2, 0, 1, 2, 1][s] % len(c)]+12)), t+s*bt/2+(.02 if s % 2 else 0), .35+.3*(s % 2), .15 if s % 2 == 0 else .10) for s in range(8) if r.random() < .88]
        if "bass" in ins: [put(pluck(hz(root+c[0]-24))*1.4, t+q*bt, .5, .30) for q in (0, 2)]
        if "brass" in ins and hi: [put(brass(hz(root+x), bar*.92), t, .35+.15*i, .05) for i, x in enumerate(c)]
        if "pulse" in ins: [put(pluck(hz(root+c[0]+(12 if s % 4 == 2 else 0)))*.9, t+s*bt/2, .5+.2*math.sin(s), .17 if s % 2 == 0 else .10) for s in range(8)]
        if "drone" in ins: put(pad(hz(root+c[0]-12), bar)+.6*pad(hz(root+c[1]-12), bar), t, .5, .13)
        if "drums" in ins:
            for q in range(4): put(np.sin(T2*(55*_t(.3)+20*np.exp(-_t(.3)*30)))*dec(_t(.3), 12), t+q*bt, .5, .36 if q % 2 == 0 else .16); q % 2 and put(bp(_n(.2, 7), 900, 6000)*dec(_t(.2), 24), t+q*bt, .5, .06)
    x = reverb(o[:, 0]*.5+o[:, 1]*.5, .9); o += .35*np.stack([x[:n], np.roll(x, 900)[:n]], 1)+0; o[:len(x)-n] += .35*x[n:, None]; return o/np.sqrt((o**2).mean())*.07*lv

def reverb(x, amt, d=None):
    """dense exponential room tail"""
    if amt <= 0: return np.zeros(len(x))
    d = d or .35+1.9*amt; h = _n(d, 77)*np.exp(-_t(d)*6.9/d); h[:int(.012*SR)] = 0; h = bp(h, 180, 4200, 1); h /= np.sqrt((h**2).sum()); n = 1 << int(np.ceil(np.log2(len(x)+len(h)))); return np.fft.irfft(np.fft.rfft(x, n)*np.fft.rfft(h, n), n)[:len(x)+len(h)]

def cached(kind, name):
    """loops are kept as int16 .npy and memory-mapped: playing them costs no RAM"""
    if os.path.isabs(name): h = hashlib.sha1(f"{name}{os.path.getmtime(name)}".encode()).hexdigest()[:12]; p = CACHE/"audio"/f"file_{h}.npy"
    else: p = CACHE/"audio"/f"{kind}_{name}_{REV}.npy"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        if os.path.isabs(name): from .voice import load_audio; x = np.repeat(load_audio(name)[:, None], 2, 1)
        elif kind == "amb": x, g = AMB[name](); x = np.stack([_loop(x[:, 0]), _loop(x[:, 1])], 1); x = x/np.sqrt((x**2).mean())*g
        else: x = score(name)
        t = p.with_name(f"{os.getpid()}{p.name}"); np.save(t, (np.clip(x, -1, 1)*32767).astype("i2")); os.replace(t, p)
    return np.load(p, mmap_mode="r")
def _file(name):
    return np.array(cached("file", name)[:, 0], "f4")/32767

SOFT = {"clearing", "woods", "field", "park"}
def steps(e):
    """footfalls matching the walk cycle"""
    n, d = e["n"], e["dur"]; o = np.zeros(int((d+.4)*SR)); soft = e["env"] in SOFT; run = e["style"] in ("run", "sprint"); r = np.random.default_rng(len(e["who"])+n)
    for k in range(n+1):
        t = (k+1)/(n+1)*d; x = (bp(_n(.16, k+40), 300, 4200)*np.sin(np.pi*_t(.16)/.16) if soft else bp(_n(.10, k % 7), 160, 2600)*dec(_t(.10), 48)+.8*np.sin(T2*112*_t(.10))*dec(_t(.10), 50))*r.uniform(.7, 1.1); i = int(t*SR); m = min(len(x), len(o)-i); m > 0 and o.__setitem__(slice(i, i+m), o[i:i+m]+x[:m])
    return o*(.05 if soft else .12)*(1.5 if run else .5 if e["style"] == "sneak" else 1)

def mix(shots, out, log=lambda *a: None):
    """shots: planned shots in order -> 48 kHz stereo WAV written block by block"""
    from . import voice
    ev, beds, mus, t0 = [], [], [], 0.0
    for sh in shots:
        d = sh["spec"]["dur"]; fo = sh["post"].get("fout")
        if beds and beds[-1][2] == sh["amb"] and abs(beds[-1][1]-t0) < 1e-6: beds[-1][1] = t0+d
        else: beds.append([t0, t0+d, sh["amb"]])
        for a in sh["audio"]:
            t = t0+a.get("t", 0)
            if a["k"] == "music": mus.append((t, a["name"], a["vol"], a.get("fade", 2)))
            else: ev.append((t, a, sh))
        t0 += d
    total = t0; N = int(round(total*SR)); ev.sort(key=lambda e: e[0]); duck = np.zeros(int(total*50)+100, "f4")
    for t, a, sh in ev:
        if a["k"] == "say": i, j = int((t-.25)*50), int((t+a["dur"]+.35)*50); duck[max(0, i):j] = 1
    k = np.hanning(41); duck = np.convolve(duck, k/k.sum(), "same"); B = 20*SR; act = []; i = 0; tmp = f"{out}.{os.getpid()}.wav"; memo = {}
    def render(a, sh):
        v = sh["verb"]; pan = 0.0
        if a["k"] == "say":
            x = voice.synth(**a["req"])["audio"].astype("f4")/32767*.95; p = [q for q in sh["spec"]["actors"].values()]; act_ = sh["spec"]["actors"].get(a["who"]); wide = sh["spec"]["cam"]["kind"] in ("wide", "xwide", "full", "group", "two")
            if act_ and not a["vo"]: pan = max(-.45, min(.45, act_["start"]["pos"][0]*(.16 if wide else .05))); x *= .78 if sh["spec"]["cam"]["kind"] in ("wide", "xwide") else 1
            wet = 0 if a["vo"] else v*.30*(1.5 if wide else 1)
        elif a["k"] == "steps": x = steps(a); wet = v*.5
        else:
            q = (a["name"], a.get("dur"))
            if q not in memo: memo[q] = np.asarray(_file(a["name"]) if os.path.isabs(a["name"]) else SFX[a["name"]](a.get("dur")), "f4"); len(memo) > 24 and memo.pop(next(iter(memo)))
            x = memo[q]*a["vol"]*.7; wet = v*.4
        y = np.stack([x*(1-max(0, pan)), x*(1+min(0, pan))], 1)
        if wet > .01: w = reverb(x, v)*wet; z = np.zeros((len(w), 2), "f4"); z[:len(y)] = y; z[:, 0] += w; z[:, 1] += np.roll(w, 700); y = z
        return y.astype("f4")
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        for s in range(0, N, B):
            e = min(N, s+B); o = np.zeros((e-s, 2), "f4"); T = np.arange(s, e)/SR
            for a, b, n in beds:
                if n and a*SR < e and b*SR > s: q0, q1 = max(s, int(a*SR)), min(e, int(b*SR)); L = cached("amb", n); ix = np.arange(q0, q1) % len(L); g = np.minimum(1, np.minimum((np.arange(q0, q1)-a*SR)/(.12*SR), (b*SR-np.arange(q0, q1))/(.12*SR))).clip(0, 1); o[q0-s:q1-s] += L[ix].astype("f4")/32767*g[:, None].astype("f4")
            for m, (a, n, vol, fade) in enumerate(mus):
                if n in ("stop", "off"): continue
                b = mus[m+1][0] if m+1 < len(mus) else total; f2 = mus[m+1][3] if m+1 < len(mus) else 1.5
                if a*SR < e and (b+f2)*SR > s:
                    q0, q1 = max(s, int(a*SR)), min(e, int((b+f2)*SR)); q = np.arange(q0, q1); L = cached("score", n); 
                    g = np.clip((q/SR-a)/max(.05, fade), 0, 1)*np.clip((b+f2-q/SR)/max(.05, f2), 0, 1); dk = 1-.62*np.interp(q/SR*50, np.arange(len(duck)), duck); o[q0-s:q1-s] += L[(q-int(a*SR)) % len(L)].astype("f4")/32767*(g*dk*vol)[:, None].astype("f4")
            while i < len(ev) and ev[i][0]*SR < e: act.append((int(ev[i][0]*SR), render(ev[i][1], ev[i][2]))); i += 1
            keep = []
            for at, y in act:
                q0, q1 = max(s, at), min(e, at+len(y)); q1 > q0 and o.__setitem__(slice(q0-s, q1-s), o[q0-s:q1-s]+y[q0-at:q1-at]); at+len(y) > e and keep.append((at, y))
            act = keep; k = .82; m = np.abs(o); o = np.where(m > k, np.sign(o)*(k+(1-k)*np.tanh((m-k)/(1-k))), o); w.writeframes((o*32000).astype("<i2").tobytes()); log(e/N)
    os.replace(tmp, out); return total

def write_srt(shots, out):
    f = lambda t: "%02d:%02d:%02d,%03d" % (t//3600, t//60 % 60, t % 60, t*1000 % 1000); t0 = 0; n = 0
    with open(out, "w", encoding="utf-8") as o:
        for sh in shots:
            for a, b, who, txt in sorted(sh["subs"]): n += 1; o.write(f"{n}\n{f(t0+a)} --> {f(t0+max(b, a+.7))}\n{txt.replace('*', '')}\n\n")
            t0 += sh["spec"]["dur"]
    return n
