"""Speech: Kokoro (offline neural TTS) with exact per-phoneme durations -> audio + viseme track."""
import hashlib, json, os, re, threading, wave
import numpy as np
from .config import ASSETS, CACHE
SR = 48000
E2M = [("ʔˌn\u0329","tn"),("ʔn\u0329","tn"),("ʔn","tn"),("ʔ","t"),("aɪ","I"),("aʊ","W"),("dʒ","ʤ"),("eɪ","A"),("tʃ","ʧ"),("ɔɪ","Y"),("əl","ᵊl"),("oʊ","O"),
       ("əʊ","O"),("ɜːɹ","ɜɹ"),("ɜː","ɜɹ"),("ɪə","iə"),("ɚ","əɹ"),("ʲ",""),("r","ɹ"),("x","k"),("ç","k"),("ɐ","ə"),("ɬ","l"),("\u0303",""),("ː",""),("e","A")]
# phoneme -> viseme (Microsoft 22 set, see blender/chars.py)
VIS = {"æ":1,"ə":1,"ʌ":1,"ᵊ":1,"ɑ":2,"a":2,"ɔ":3,"ɒ":3,"ɛ":4,"A":4,"ʊ":4,"ɜ":5,"i":6,"ɪ":6,"j":6,"u":7,"w":7,"O":8,"o":8,"W":9,"Y":10,"I":11,"h":12,"ɹ":13,"l":14,
       "s":15,"z":15,"ʃ":16,"ʧ":16,"ʤ":16,"ʒ":16,"θ":17,"ð":17,"f":18,"v":18,"d":19,"t":19,"n":19,"ɾ":19,"k":20,"ɡ":20,"g":20,"ŋ":20,"p":21,"b":21,"m":21}
OPEN = {1:.8,2:1,3:.9,4:.75,5:.7,6:.6,7:.8,8:.9,9:1,10:.9,11:1,12:.5,13:.65,14:.65,15:.55,16:.7,17:.65,18:.8,19:.55,20:.55,21:1}
FAST = {"angry":1.07,"excited":1.1,"scared":1.08,"shout":1.04,"sad":.88,"tender":.92,"tired":.86,"whisper":.92,"quiet":.95,"surprised":1.04,"cry":.88,"slow":.82,"fast":1.18}
GAIN = {"angry":1.15,"shout":1.5,"excited":1.15,"whisper":.42,"quiet":.65,"sad":.8,"tender":.8,"tired":.75,"cry":.8}
_sess = None; _lk = threading.Lock()

def clean(t):
    t = t.replace("\u2019", "'").replace("\u2014", " -- ").replace("*", "")
    t = re.sub(r"\s*--+\s*", ", ", t); t = re.sub(r"\.\.\.+", "…", t)
    t = re.sub(r"\b[A-Z]{2,}\b", lambda m: m[0] if m[0] in ("OK", "TV", "USA", "DNA") else m[0].lower(), t)
    return re.sub(r"\s+", " ", t).strip(" ,") or "…"

def g2p(text, lang="en-us"):
    import espeakng_loader
    from phonemizer.backend.espeak.wrapper import EspeakWrapper as W
    W.set_library(espeakng_loader.get_library_path())
    if hasattr(W, "set_data_path"): W.set_data_path(espeakng_loader.get_data_path())
    from phonemizer.backend import EspeakBackend
    if not hasattr(g2p, "b"): g2p.b = {}
    if lang not in g2p.b: g2p.b[lang] = EspeakBackend(lang, preserve_punctuation=True, with_stress=True)
    p = g2p.b[lang].phonemize([text], strip=True)[0]
    for a, b in E2M: p = p.replace(a, b)
    return p

def session():
    global _sess
    if _sess is None:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.log_severity_level = 3; o.intra_op_num_threads = max(1, (os.cpu_count() or 2)//2)
        _sess = (ort.InferenceSession(os.fspath(ASSETS/"voice"/"model.onnx"), o, providers=["CPUExecutionProvider"]),
                 json.load(open(ASSETS/"voice"/"tokenizer.json", encoding="utf-8"))["model"]["vocab"])
    return _sess

def resample(x, ratio):
    """length -> len/ratio (ratio>1 raises pitch and formants), band-limited"""
    n = len(x); m = int(round(n/ratio)); X = np.fft.rfft(x); k = m//2+1
    Y = np.zeros(k, complex); c = min(k, len(X)); Y[:c] = X[:c]
    return np.fft.irfft(Y, m)*(m/n)

def shape(x, sr, curve):
    f = np.fft.rfftfreq(len(x), 1/sr); return np.fft.irfft(np.fft.rfft(x)*curve(f), len(x))
band = lambda lo, hi, o=4: (lambda f: 1/np.sqrt(1+(lo/np.maximum(f, 1e-3))**(2*o))/np.sqrt(1+(f/hi)**(2*o)))

def _style(spec, n):
    acc = 0; names = spec.split("+")
    for v in names: acc = acc+np.fromfile(ASSETS/"voice"/f"{v}.bin", "<f4").reshape(-1, 256)[min(n, 509)]
    return (acc/len(names))[None].astype("f4")

def names(spec): return [v for v in spec.split("+") if v]

def path(text, voice="am_puck", pitch=1.0, speed=1.0, tags=(), fx=None, audio=None):
    key = hashlib.sha1(json.dumps([7, text, voice, pitch, speed, sorted(tags), fx, audio and [audio, os.path.getmtime(audio)]]).encode()).hexdigest()[:20]; return CACHE/"voice"/f"{key}.npz"
def cached(**k): return path(**k).exists()

def synth(text, voice="am_puck", pitch=1.0, speed=1.0, tags=(), fx=None, audio=None):
    """-> dict(dur, audio int16 path-cached array @48k mono, vis=[(t, viseme, weight)], env=[rms @50Hz])"""
    p = path(text, voice, pitch, speed, tags, fx, audio)
    if p.exists():
        z = np.load(p); return dict(dur=float(z["dur"]), audio=z["audio"], vis=z["vis"].tolist(), env=z["env"].tolist())
    for t in tags: speed *= FAST.get(t, 1)
    if "shout" in tags: pitch *= 1.04
    with _lk:
        sess, vocab = session(); ph = g2p(clean(text), "en-gb" if voice[0] == "b" else "en-us")
        ids = [(c, vocab[c]) for c in ph if c in vocab]; wavs, marks, t0 = [], [], 0.0
        # long lines: split on punctuation to stay inside the model's context
        chunks, cur = [], []
        for c in ids:
            cur.append(c)
            if (len(cur) > 180 and c[0] in ".!?…,;") or len(cur) > 480: chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        for ch in chunks:
            tok = [0]+[i for _, i in ch]+[0]
            w, d = sess.run(None, dict(input_ids=np.array([tok], "i8"), style=_style(voice, len(ch)), speed=np.array([speed/pitch], "f4")))
            w, d = w.ravel(), d.ravel().astype(float); fr = len(w)/24000/max(d.sum(), 1e-6); e = np.concatenate([[0], np.cumsum(d)])*fr
            marks += [(t0+e[i+1], t0+e[i+2], c) for i, (c, _) in enumerate(ch)]; wavs.append(w); t0 += len(w)/24000
    x = np.concatenate(wavs).astype(float)
    x = resample(x, pitch*24000/SR); marks = [(a/pitch, b/pitch, c) for a, b, c in marks]
    if audio:                                    # the user's own recording: keep the phoneme order, warp to the spoken span
        x = load_audio(audio)
    r = np.sqrt(np.convolve(x*x, np.ones(960)/960, "same")); on = np.nonzero(r > .02*max(r.max(), 1e-9))[0]
    a, b = (max(0, on[0]-1200), min(len(x), on[-1]+2400)) if len(on) else (0, len(x))
    if audio:
        s0, s1 = marks[0][0], marks[-1][1]; k = ((b-a)/SR)/max(s1-s0, .01); marks = [((m0-s0)*k+a/SR, (m1-s0)*k+a/SR, c) for m0, m1, c in marks]
    x = x[a:b]; marks = [(m0-a/SR, m1-a/SR, c) for m0, m1, c in marks]
    ref = np.percentile(np.abs(x), 98) or 1; x = x/ref*.32
    if "whisper" in tags:                        # noise-excited version of the speech spectrum
        rng = np.random.default_rng(1); e = np.sqrt(np.convolve(x*x, np.ones(480)/480, "same")); x = .25*x+.9*shape(rng.standard_normal(len(x))*e, SR, band(900, 7000, 2))
    if fx in ("phone", "radio"): x = np.tanh(shape(x, SR, band(380, 3200, 4))*5)*.3
    if fx == "megaphone": x = np.tanh(shape(x, SR, band(500, 3600, 3))*12)*.42
    if fx == "hologram": x = x*(.9+.1*np.sin(np.arange(len(x))*2*np.pi*31/SR)); x[700:] += .35*x[:-700]
    g = 1.0
    for t in tags: g *= GAIN.get(t, 1)
    x = np.clip(x*g, -.98, .98); f = min(240, len(x)//4); w = np.linspace(0, 1, f); x[:f] *= w; x[-f:] *= w[::-1]
    vis = []
    for m0, m1, c in marks:
        if c in VIS: v = VIS[c]; vis.append((float(round((m0+m1)/2, 3)), v, float(round(OPEN[v]*min(1, .55+(m1-m0)*5), 3)), float(round(max(.05, (m1-m0)), 3))))
        elif c in ".!?…,;": vis.append((float(round((m0+m1)/2, 3)), 0, 1, float(round(max(.06, m1-m0), 3))))
    h = SR//50; n = len(x)//h+1; env = np.sqrt(np.add.reduceat(np.pad(x, (0, n*h-len(x)))**2, np.arange(0, n*h, h))/h)
    p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_name(f"{p.stem}.{os.getpid()}.tmp.npz")
    A = (x*32767).astype("i2"); np.savez_compressed(tmp, dur=len(x)/SR, audio=A, vis=np.array(vis, float).reshape(-1, 4), env=env.round(4)); os.replace(tmp, p)
    return dict(dur=len(x)/SR, audio=A, vis=vis, env=env.round(4).tolist())

def estimate(text, speed=1.0, tags=()):
    """timing without a model (planning, or when speech is switched off)"""
    d = max(.5, len(clean(text))/15.5/speed)+.12*len(re.findall(r"[,.!?;]", text)); n = max(1, int(d*7))
    return dict(dur=d, audio=None, vis=[((i+.5)*d/n, (1, 19, 4, 21, 8, 15)[i % 6], .7, d/n) for i in range(n)], env=[.12]*int(d*50))

def load_audio(path):
    from .ff import ffmpeg
    import subprocess
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", os.fspath(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if raw.returncode: raise RuntimeError(f"cannot read audio {path}: {raw.stderr.decode(errors='replace')[:200]}")
    return np.frombuffer(raw.stdout, "<f4").astype(float)
