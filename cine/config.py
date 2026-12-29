"""Quality presets and paths. Nothing here is platform specific."""
import os, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = pathlib.Path(os.environ.get("CINE_HOME") or ROOT/".cine")
ASSETS, CACHE, WORK = HOME/"assets", HOME/"cache", HOME/"work"

# samples are (cycles, eevee). step=2 renders every other frame and repeats it (previews only).
PRESETS = {
    "draft":  dict(res=(480, 270),   spp=(2, 4),    step=3, tex=512,  subdiv=0, blur=False, bounces=2, detail=.35, crf=28, fmt="JPEG"),
    "preview":dict(res=(512, 288),   spp=(4, 8),    step=2, tex=512,  subdiv=0, blur=False, bounces=3, detail=.5,  crf=26, fmt="JPEG"),
    "low":    dict(res=(960, 540),   spp=(6, 16),   step=1, tex=1024, subdiv=1, blur=False, bounces=3, detail=.75, crf=22, fmt="JPEG"),
    "medium": dict(res=(1280, 720),  spp=(16, 32),  step=1, tex=2048, subdiv=1, blur=True,  bounces=4, detail=1,   crf=20, fmt="PNG"),
    "rtx":    dict(res=(1920, 1080), spp=(28, 48),  step=1, tex=2048, subdiv=1, blur=True,  bounces=6, detail=1,   crf=18, fmt="PNG"),
    "high":   dict(res=(1920, 1080), spp=(64, 64),  step=1, tex=2048, subdiv=1, blur=True,  bounces=6, detail=1,   crf=18, fmt="PNG"),
    "ultra":  dict(res=(3840, 2160), spp=(192, 128),step=1, tex=4096, subdiv=2, blur=True,  bounces=8, detail=1.2, crf=16, fmt="PNG"),
}
def ensure():
    for d in (ASSETS, CACHE, WORK): d.mkdir(parents=True, exist_ok=True)
