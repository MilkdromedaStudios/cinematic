"""FFmpeg: locate, pick the fastest working encoder, encode segments, assemble."""
import functools, json, os, shutil, subprocess, sys
from .config import CACHE

@functools.lru_cache
def ffmpeg():
    for c in (os.environ.get("CINE_FFMPEG"), shutil.which("ffmpeg")):
        if c and os.path.exists(c): return c
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

def run(args, stdin=None, check=True):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-v", "error", "-y", *map(str, args)], stdin=stdin or subprocess.DEVNULL, capture_output=True)
    if check and r.returncode: raise RuntimeError("ffmpeg failed: "+r.stderr.decode(errors="replace")[-900:])
    return r

HW = [("h264_nvenc", ["-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "{q}", "-b:v", "0"]),
      ("h264_qsv", ["-preset", "slow", "-global_quality", "{q}"]),
      ("h264_amf", ["-quality", "quality", "-rc", "cqp", "-qp_i", "{q}", "-qp_p", "{q}"]),
      ("h264_vaapi", ["-qp", "{q}"]), ("h264_videotoolbox", ["-q:v", "65"])]
CPU = ("libx264", ["-preset", "medium", "-crf", "{q}"])

@functools.lru_cache
def encoder(force=None):
    """first hardware H.264 encoder that really encodes a test clip, else libx264"""
    if force in ("cpu", "libx264"): return CPU[0]
    for n, a in HW:
        if force and force != "auto" and force != n: continue
        if n == "h264_vaapi" and not os.path.exists("/dev/dri/renderD128"): continue
        try:
            if run(_vin(n)+["-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=0.3"]+_enc(n, 23, "format=yuv420p")+["-f", "null", "-"], check=False).returncode == 0: return n
        except OSError: pass
    return CPU[0]

def _vin(n): return ["-vaapi_device", "/dev/dri/renderD128"] if n == "h264_vaapi" else []
def _enc(n, q, vf):
    a = dict(HW+[CPU])[n]
    vf += ",format=nv12,hwupload" if n == "h264_vaapi" else ",format=yuv420p" if n not in ("h264_qsv", "h264_amf") else ",format=nv12"
    return ["-vf", vf, "-c:v", n]+[x.format(q=q) for x in a]+["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]

def look(spec, w, h, fps, n, grade):
    """finishing filters for one shot: grade, bloom, grain, vignette, fades"""
    d = n/fps; f = [f"scale={w}:{h}:flags=lanczos"]
    if grade.get("calm"): a, b_ = {1: (.02, .04), 2: (.04, .08)}[grade["calm"]]; f.append("atadenoise="+":".join(f"{i}a={a}:{i}b={b_}" for i in range(3))+":s=5")      # averages over time where nothing moves: no boiling, no ghosts
    if grade.get("sharp"): f.append("unsharp=5:5:0.35")
    look = grade.get("look", "")
    f += {"warm": ["colorbalance=rm=.05:bm=-.05:rh=.03:bh=-.03"], "cool": ["colorbalance=rm=-.05:bm=.05:bs=.04"], "memory": ["eq=saturation=.80:gamma=1.06", "colorbalance=rm=.015:gm=.005:bm=-.01"],
          "bleak": ["eq=saturation=.5:contrast=1.06:gamma=.94", "colorbalance=bm=.04"], "dream": ["eq=saturation=1.15:gamma=1.08"], "noir": ["hue=s=0", "eq=contrast=1.2"]}.get(look, [])
    if grade.get("grain", 1): f.append("noise=alls=2:allf=t")
    f.append("vignette=PI/14")
    for k, side in ((spec.get("fin"), "in"), (spec.get("fout"), "out")):
        if k: f.append(f"fade=t={side}:st={0 if side == 'in' else max(0, d-k[1]):.3f}:d={k[1]}:color={k[0]}")
    return ",".join(f)

def encode_segment(pattern, fps_in, n, dst, spec, w, h, fps, q, enc, grade, overlays=()):
    """frames -> one mp4 segment. Every segment shares codec parameters so the final join is a stream copy.
    overlays: (png, start, end, fade in, fade out) in seconds"""
    vf = look(spec, w, h, fps, n, grade); b = grade.get("bloom", 0); tmp = os.fspath(dst)+".tmp.mp4"; d = n/fps
    ins = ["-framerate", fps_in, "-start_number", "0", "-i", pattern]; fade = [x for x in vf.split(",") if x.startswith("fade=")]; body = [x for x in vf.split(",") if not x.startswith("fade=")]
    g = f"[0:v]{body[0]}"       # scale first, filters on the few source frames, then repeat them up to the output rate
    if b: g += f",format=gbrp,split[a][b];[b]curves=all='0/0 0.62/0 1/1',gblur=sigma={max(3, h//54)}[c];[a][c]blend=all_mode=screen:all_opacity={b}"
    g += "".join(","+x for x in body[1:])+",tpad=stop_mode=clone:stop_duration=1"+(f",minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none" if grade.get("tween") else "")+f",fps={fps}:round=up:start_time=0"
    for i, (p, a0, a1, fi, fo) in enumerate(overlays, 1):
        ins += ["-loop", 1, "-framerate", fps, "-t", f"{d+.1:.3f}", "-i", os.fspath(p)]; a0 = max(0, a0); al = "format=rgba"+(f",fade=t=in:st={a0:.3f}:d={fi:.3f}:alpha=1" if fi > 0 else "")+(f",fade=t=out:st={max(a0, a1-fo):.3f}:d={fo:.3f}:alpha=1" if fo > 0 else "")
        g += f"[v{i}];[{i}:v]{al}[t{i}];[v{i}][t{i}]overlay=0:0:format=auto:enable='between(t,{a0:.3f},{a1:.3f})'"
    g += "".join(","+x for x in fade); enc_a = _enc(enc, q, "null"); g += ","+enc_a[1].replace("null,", "")+"[o]"
    run(_vin(enc)+ins+["-filter_complex", g, "-map", "[o]", "-frames:v", n]+enc_a[2:]+["-r", fps, "-g", int(fps*2), "-video_track_timescale", 90000, "-an", tmp])
    os.replace(tmp, dst)

def join(segments, audio, dst, meta=None, srt=None, reencode=None):
    lst = CACHE/f"join_{os.getpid()}.txt"
    lst.write_text("".join("file '%s'\n" % os.fspath(s).replace("\\", "/").replace("'", "'\\''") for s in segments), encoding="utf-8")
    a = ["-f", "concat", "-safe", "0", "-i", lst]+(["-i", audio] if audio else [])+(["-i", srt] if srt else [])
    a += ["-map", "0:v"]+(["-map", "1:a"] if audio else [])+(["-map", f"{2 if audio else 1}:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"] if srt else [])
    a += (_enc(*reencode, "null") if reencode else ["-c:v", "copy"])+["-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart"]
    if meta: a += ["-metadata", f"title={meta}"]
    tmp = os.fspath(dst)+".tmp.mp4"
    try: run(a+[tmp]); os.replace(tmp, dst)
    finally: lst.unlink(missing_ok=True)

def join_films(files, dst):
    """concatenate finished films (reels) without re-encoding the picture"""
    lst = CACHE/f"reels_{os.getpid()}.txt"; lst.write_text("".join("file '%s'\n" % os.path.abspath(f).replace("\\", "/").replace("'", "'\\''") for f in files), encoding="utf-8"); tmp = os.fspath(dst)+".tmp.mp4"
    try: run(["-f", "concat", "-safe", "0", "-i", lst, "-map", "0:v", "-map", "0:a?", "-c", "copy", "-movflags", "+faststart", tmp]); os.replace(tmp, dst)
    finally: lst.unlink(missing_ok=True)
