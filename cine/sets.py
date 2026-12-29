"""Set metadata shared by the planner (no Blender) and the set builders.

Every set is dressed around the origin. +Y is upstage (the back wall), -Y is where
group shots are taken from. `marks` are named floor positions usable as `MAYA walk door`.
"""

def _s(bounds, marks=None, inside=True, verb=0.0, amb=None, h=3.0, **k):
    return dict(bounds=bounds, marks=marks or {}, inside=inside, verb=verb, amb=amb, h=h, **k)

SETS = {
    "studio":    _s((-6, -6, 6, 6), inside=False),
    "gym":       _s((-10, -7, 10, 7), dict(tA=(-1.3, 1.45), tB=(1.3, 1.45), tC=(3.9, 1.45), tD=(-3.9, 1.45), judge=(0, -.35), center=(0, -2),
                    door=(-9, 5), stage=(6, 5.4), wall=(-5, 6.2), bleachers=(8, 5)), verb=.55, amb="crowd", h=7),
    "bleachers": _s((-5, -3, 5, 4), dict(left=(-1.6, 0), right=(1.6, 0), floor=(0, .1)), verb=.4, h=5),
    "classroom": _s((-4.5, -4.2, 4.5, 4), dict(d1=(-1.6, .1), d2=(0, .1), d3=(1.6, .1), d4=(-1.6, 1.8), d5=(0, 1.8), d6=(1.6, 1.8),
                    board=(0, -3.2), window=(-3.8, .5), door=(3.8, -3)), verb=.25, amb="room"),
    "hallway":   _s((-9, -1.7, 9, 1.7), dict(lockers=(0, .75), lA=(-.55, .8), lB=(.55, .8), left=(-6, 0), right=(6, 0)), verb=.45, amb="hall"),
    "bathroom":  _s((-2, -2.5, 2, 1.5), dict(sink=(0, .55)), verb=.6),
    "library":   _s((-5, -4, 5, 4), dict(table=(0, .9), shelf=(-2.6, 2.6)), verb=.2, amb="room"),
    "kitchen":   _s((-3.4, -3.4, 3.4, 2.8), dict(table=(-.9, .0), stove=(1.2, 1.75), door=(-3, 1.4), fridge=(2.6, 1.7), sit1=(-1.6, .1), sit2=(-.2, .1)), verb=.15, amb="room"),
    "bedroom_m": _s((-2.8, -3, 2.8, 2.2), dict(bed=(-1.5, .9), desk=(1.5, 1.05), wall=(.3, 1.6), door=(2.4, -1), floor=(.2, -.2)), verb=.1, amb="room"),
    "bedroom_t": _s((-2.6, -3, 2.6, 2.2), dict(bed=(-1.1, .8), door=(2.2, -1), floor=(.8, -.2)), verb=.1, amb="clocks"),
    "shop":      _s((-3.6, -3.6, 3.6, 2.9), dict(bench=(1.1, 1.35), counter=(-1.2, .9), door=(-3.1, -1.4), stairs=(3.1, 1.6), floor=(0, -.4), drawers=(-2.6, 1.9)), verb=.1, amb="clocks"),
    "workshop":  _s((-3, -3, 3, 2), dict(left=(-.42, 1.0), right=(.42, 1.0)), verb=.12, amb="clocks"),
    "garage":    _s((-3.2, -3.2, 3.2, 2.8), dict(shelf=(1.4, 1.8), door=(-2.8, -1), floor=(0, -.3)), verb=.3),
    "diner":     _s((-4, -3, 4, 2.8), dict(b1=(-.75, .75), b2=(.75, .75), door=(3.4, -1.5)), verb=.2, amb="crowd"),
    "stage":     _s((-6, -4, 6, 3.5), dict(mic=(0, .6), left=(-2, .8), right=(2, .8)), verb=.5, amb="crowd", h=6),
    "school":    _s((-30, -20, 30, 9), dict(rack=(-1.0, .6), ramp=(1.0, .6), steps=(0, 3.6), left=(-9, 0), right=(9, 0)), inside=False, amb="birds"),
    "fence":     _s((-20, -14, 20, 14), dict(a=(-.5, .5), b=(.5, .5), gap=(2.2, .9)), inside=False, amb="birds"),
    "woods":     _s((-30, -20, 30, 20), dict(left=(-9, 0), right=(9, 0), log=(0, .9)), inside=False, amb="forest"),
    "clearing":  _s((-20, -20, 20, 20), dict(rimL=(-2.1, .3), rimR=(2.1, .3), inL=(-.55, .1), inR=(.55, .1), log=(0, 2.7)), inside=False, amb="forest"),
    "street":    _s((-40, -9, 40, 8), dict(left=(-8, -1), right=(8, -1), center=(0, -2.6), shopdoor=(0, 2.4), curb=(1.5, .6)), inside=False, amb="town"),
    "house":     _s((-20, -14, 20, 7), dict(door=(0, 3.4), step=(0, 2.6), lawn=(-2, 0), drive=(5, 0), left=(-9, -1), right=(9, -1)), inside=False, amb="birds"),
    "roof":      _s((-4, -4, 4, 3), dict(a=(-.5, .55), b=(.5, .55)), inside=False, amb="birds"),
    "field":     _s((-40, -30, 40, 30), dict(left=(-6, 0), right=(6, 0), truck=(2.5, 2.4)), inside=False, amb="crickets"),
    "highway":   _s((-80, -20, 80, 20), dict(left=(-20, 0), right=(20, 0)), inside=False, amb="wind"),
    "park":      _s((-30, -14, 40, 14), dict(left=(-8, 0), right=(8, 0)), inside=False, amb="birds"),
    "space":     _s((-99, -99, 99, 99), inside=False),
}
ALIASES = {"bedroom": "bedroom_m", "courtyard": "fence", "exterior": "school", "forest": "woods", "crater": "clearing", "lab": "workshop",
           "clockshop": "shop", "road": "highway", "void": "studio"}

def resolve(name):
    n = ALIASES.get(name, name)
    if n not in SETS:
        raise KeyError(f"unknown env '{name}'. Available: {', '.join(sorted(SETS))}")
    return n

# named resting places for props: (x, y, z of the surface)
SURF = {
    "gym": {"tableA": (-1.32, 1.95, .74), "tableB": (1.32, 1.95, .74), "tableC": (3.95, 1.85, .74), "tableD": (-3.95, 1.85, .74)}, "kitchen": {"table": (-.9, -.55, .80), "counter": (-1.6, 2.35, .92)},
    "shop": {"counter": (-1.2, 1.5, .99), "bench": (1.35, 2.05, .75)}, "workshop": {"bench": (0, 1.50, .875)}, "bedroom_m": {"desk": (1.5, 1.6, .73), "bed": (-1.5, .6, .53), "nightstand": (-.62, 1.65, .53)},
    "bedroom_t": {"crate": (-.45, 1.65, .43), "bed": (-1.35, .6, .53)}, "classroom": {"d1": (-2.4, -.52, .74), "d2": (-.8, -.52, .74), "d3": (.8, -.52, .74), "teacher": (-2.5, -3.2, .79)},
    "clearing": {"rock": (0, 0, -.36), "pit": (0, 0, -.62)}, "garage": {"table": (.1, 2.35, .80), "shelf": (1.4, 2.5, 1.12)}, "diner": {"table": (0, 1.6, .76)}, "library": {"table": (0, .1, .79)}, "bathroom": {"counter": (0, 1.15, .88)},
}
# seats: (x, y, facing degrees [0 = towards the camera side], seat height)
SEATS = {
    "kitchen": {"sit1": (-1.6, .12, 0, .47), "sit2": (-.2, .12, 0, .47), "sit3": (-.9, -1.35, 180, .47)}, "classroom": {f"c{r*4+c+1}": (-2.4+c*1.6, .22+r*1.35, 0, .44) for r in range(3) for c in range(4)}, "bedroom_m": {"bedside": (-1.02, .6, 90, .50), "deskchair": (1.55, 1.12, 180, .46)},
    "bedroom_t": {"bedside": (-.87, .5, 90, .50)}, "diner": {"b1": (-.78, 1.55, 90, .45), "b2": (.78, 1.55, -90, .45)}, "roof": {"a": (-.5, .55, 0, .18), "b": (.5, .55, 0, .18)}, "clearing": {"logL": (-.55, 3.2, 0, .42), "logR": (.55, 3.2, 0, .42)},
    "woods": {"logL": (-.6, 1.55, 0, .42), "logR": (.6, 1.55, 0, .42)}, "library": {"l1": (-.6, 1.0, 0, .47), "l2": (.6, 1.0, 0, .47)}, "fence": {"bench": (-3.6, .6, 0, .44), "benchR": (-3.2, .6, 0, .44)}, "street": {"bench": (-2.8, 3.5, 0, .57)}, "park": {"bench": (-2.5, 2.0, 0, .44), "benchR": (-2.1, 2.0, 0, .44)},
    "house": {"step1": (-.4, 3.55, 0, .18), "step2": (.4, 3.55, 0, .18)}, "school": {"bench": (4.4, 3.4, 0, .44), "benchR": (4.9, 3.4, 0, .44)}, "library2": {},
}
BEDS = {"bedroom_m": (-1.55, .92, 0, .53), "bedroom_t": (-1.35, .92, 0, .53)}   # hips position when lying, head towards +Y

import math
def ground(env, x, y):
    if env == "clearing":
        r = math.hypot(x, y); return -.62*(1-min(1, (r/1.35)**2)) if r < 1.35 else .20*math.exp(-((r-1.6)/.32)**2) if r < 5 else 0
    if env == "street": return .13 if y > -.62 or y < -9 else 0
    if env == "roof": return .3-(1.2-y)*.2857 if y < 1.2 else .3-(y-1.2)*.29
    if env == "school": return .15 if 4.7 < y < 5.45 else .30 if y >= 5.45 else 0
    if env == "house": return .18 if abs(x) < 1 and 3.4 < y < 4.6 else 0
    return 0
