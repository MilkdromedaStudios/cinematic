"""Procedural sets, dressed with CC0 models. One function per entry of cine.sets.SETS; +Y is the back wall.
The planner reads the string literals passed to model()/surf()/sky() here to know what to download."""
import math, random
import bpy
from mathutils import Vector
from kit import *
import kit, props
from cine.sets import SETS
U = random.uniform
SKY = dict(day=("kloofendal_48d_partly_cloudy_puresky", 1.0, 4.2, 5600, 46, 215), morning=("qwantani_morning_puresky", .9, 3.6, 4300, 24, 235), evening=("evening_road_01_puresky", .8, 2.6, 3000, 12, 235), dusk=("qwantani_dusk_2_puresky", .8, .5, 3200, 8, 235),
           night=("qwantani_night_puresky", .11, .55, 11000, 42, 220), dawn=("qwantani_sunrise_puresky", .8, 1.6, 3000, 9, 125), overcast=("kloofendal_overcast_puresky", 1.0, .5, 6500, 60, 215), moonrise=("qwantani_moonrise_puresky", .16, .45, 9000, 25, 215))
TOD = {"noon": "day", "afternoon": "day", "sunset": "evening", "midnight": "night", "later": "day"}
class Ctx: pass
C = Ctx()

def sky(tod, inside=False):
    name, st, sun, k, el, az = SKY[tod]; sc = bpy.context.scene; w = sc.world; t = kit.nodes(w); bg = next(n for n in t.nodes if n.type == "BACKGROUND"); d = ph_dir(name); f = d and d/f"{name}.hdr"
    if f and f.exists():
        e = t.nodes.new("ShaderNodeTexEnvironment"); e.image = bpy.data.images.load(str(f), check_existing=True); v = t.nodes.new("ShaderNodeVectorMath"); v.operation = "MULTIPLY"; v.inputs[1].default_value = dict(night=(.30, .48, 1.0), moonrise=(.4, .55, 1.0), dusk=(.75, .8, 1.0)).get(tod, (1, 1, 1)); t.links.new(e.outputs[0], v.inputs[0]); t.links.new(v.outputs[0], bg.inputs[0])
    else: bg.inputs[0].default_value = dict(night=(.01, .02, .05, 1), evening=(.7, .45, .3, 1)).get(tod, (.45, .62, .9, 1))
    bg.inputs[1].default_value = st; a, e_ = R(az), R(el); dr = Vector((math.cos(a)*math.cos(e_), math.sin(a)*math.cos(e_), math.sin(e_)))
    o = light("SUN", (0, 0, 20), sun, kelvin(k), .012 if tod != "overcast" else .5, None, name="sun"); o.rotation_euler = dr.to_track_quat("Z", "Y").to_euler(); return o

def room(x0, y0, x1, y1, h, wall, floor, ceil=None, windows=(), doors=(), trim=None, skirt=True, wains=None):
    """windows/doors: (side n|s|e|w, centre, width, sill, height); returns window descriptions"""
    T = .12; trim = trim or mat("trim", (.78, .76, .71), .5); box("floor", (x1-x0+.4, y1-y0+.4, .1), ((x0+x1)/2, (y0+y1)/2, -.05), floor, bev=0); box("ceil", (x1-x0+.4, y1-y0+.4, .1), ((x0+x1)/2, (y0+y1)/2, h+.05), ceil or surf("white_plaster_02", 2.8, paint=(.72, .71, .68), rv=.8, depth=.003), bev=0); out = []
    for s in "nsew":
        ns = s in "ns"; a0, a1 = (x0, x1) if ns else (y0, y1); at = dict(n=y1+T/2, s=y0-T/2, e=x1+T/2, w=x0-T/2)[s]; hs = sorted([(c-w/2, c+w/2, z, z+hh, "win") for q, c, w, z, hh in windows if q == s]+[(c-w/2, c+w/2, 0, hh, "door") for q, c, w, _, hh in doors if q == s])
        P = lambda a, b, z0, z1, m, t=T, off=0, bev=0: b-a > .005 and z1-z0 > .005 and box("wall", (b-a, t, z1-z0) if ns else (t, b-a, z1-z0), ((a+b)/2, at+off, (z0+z1)/2) if ns else (at+off, (a+b)/2, (z0+z1)/2), m, bev=bev)
        q = a0-T; inn = -1 if s in "ne" else 1
        for a, b, z0, z1, kind in hs+[(a1+T, a1+T, 0, h, "end")]:
            P(q, a, 0, h, wall)
            if skirt: P(q, a, 0, .10, trim, .02, inn*(T/2+.01))
            if wains: P(q, a, .0, 1.15, wains, .012, inn*(T/2+.006))
            if kind == "end": break
            P(a, b, 0, z0, wall); P(a, b, z1, h, wall); fr = .05
            for e0, e1, f0, f1 in ((a-fr, a, z0-fr, z1+fr), (b, b+fr, z0-fr, z1+fr), (a, b, z1, z1+fr), (a, b, z0-fr, z0)):
                if kind == "door" and f0 < 0: f0 = 0
                P(e0, e1, f0, f1, trim, T+.05, 0, .004)
            if kind == "win":
                P((a+b)/2-.015, (a+b)/2+.015, z0, z1, trim, .04); P(a, b, (z0+z1)/2-.015, (z0+z1)/2+.015, trim, .04); out.append((s, (a+b)/2, b-a, z0, z1, at)); g = kit.clear("wglass", 1.5, .006, (.93, .97, .96)); P(a, b, z0, z1, g, .006)
            else:
                P(a+.01, b-.01, .01, z1, surf("dark_wood", 1.2, (.22, .12, .06)) if not C.kw.get("whitedoor") else trim, .045, -inn*.02); kn = ((b-.09), at+inn*.05) if ns else (at+inn*.05, b-.09); ball("knob", .028, (*kn, 1.0), mat("brass", "brass", .3, 1))
            q = b
    for s, c, w, z0, z1, at in out: _window_light(s, c, w, z0, z1, at)
    return out
def _window_light(s, c, w, z0, z1, at):
    t = C.tod; p, k = dict(day=(150, 6200), morning=(140, 5000), evening=(75, 3000), dusk=(26, 7000), night=(9, 11000), dawn=(55, 3600), overcast=(110, 7000), moonrise=(12, 9000))[t]; ns = s in "ns"; o = -1 if s in "ne" else 1; z = (z0+z1)/2; loc = (c, at-o*.12, z) if ns else (at-o*.12, c, z); tg = (c, at+o*3, z-1.1) if ns else (at+o*3, c, z-1.1)
    l = light("AREA", loc, p*w*(z1-z0), kelvin(k), w, tg, size_y=z1-z0, name="window"); l.rotation_euler = (Vector(tg)-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if t in ("morning", "day", "evening", "dawn"):       # a hard shaft of sun through the glass
        q = light("SPOT", (c+1.5, at-o*5, z+(2.2 if t != "day" else 4)) if ns else (at-o*5, c+1.2, z+(2.2 if t != "day" else 4)), 900 if t != "evening" else 700, kelvin(k-900), .05, (c, at, z) if ns else (at, c, z), spot=22, name="shaft")
def ceiling(xs, ys, h, power=60, k=4000, size=(1.2, .3)):
    if C.kw.get("lights") == "off": power = 0
    for x in xs:
        for y in ys:
            box("tube", (size[0], size[1], .05), (x, y, h-.03), mat("fluoro", kelvin(k), .5, emit=7 if power else 0)); 
            if power: light("AREA", (x, y, h-.07), power, kelvin(k), size[0], (x, y, 0), size_y=size[1], name="ceiling")
def pendant(x, y, z, power, k=3300, h=3): cyl("cord", .004, h-z, (x, y, (h+z)/2), mat("cord", (.02, .02, .02), .6), bev=0); cyl("shade", .17, .16, (x, y, z), mat("shade"+C.name, C.kw.get("shade", (.10, .20, .16)), .4, coat=.3), r2=.05, caps=False).modifiers.new("s", "SOLIDIFY").thickness = .004; ball("bulb", .035, (x, y, z-.03), mat("bulb", kelvin(k), .4, emit=25 if power else 0)); power and light("POINT", (x, y, z-.09), power, kelvin(k), .05, name="pendant")
def wall_clock(x, y, z, rot=0): model("wall_clock", (x, y, z), rot, 1.0, ground=False)
def shelf_of_books(x, y, z, w, rot=0, n=None, rng=None):
    rng = rng or random; e = empty("books", (x, y, z)); e.rotation_euler.z = R(rot); a = -w/2
    while a < w/2-.05:
        t, h, d = rng.uniform(.018, .05), rng.uniform(.17, .27), rng.uniform(.13, .18); c = rng.choice(["maroon", "navy", "olive", "teal", "brown", "cream", "charcoal", "mustard", "forest", "crimson", "tan"]); box("book", (t-.002, d, h), (a+t/2, 0, h/2), mat("book"+c, c, .7), e, .002); a += t
        if rng.random() < .07: a += .06
def frame_photo(x, y, z, w=.24, h=.18, rot=0, img=None, col="tan"): e = empty("frame", (x, y, z)); e.rotation_euler.z = R(rot); box("fr", (w+.04, .02, h+.04), (0, 0, 0), mat("frm", (.12, .07, .04), .4), e); box("mt", (w, .004, h), (0, -.011, 0), mat("mt"+str(col), col, .7, noise=.5, bscale=12), e, 0); return e
def person_shape(p, x, z, s, c): ball("hd", .11*s, (x, 0, z+.30*s), mat("skn", (.45, .28, .18), .6), p, 12, (.8, .1, 1)); ball("bd", .2*s, (x, 0, z), mat("sh"+c, c, .8), p, 12, (.9, .1, 1))
def floor_quad(name, x0, y0, x1, y1, m, z=0): return mesh(name, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], m)
def extra_props(lst):
    for kind, loc, rot, kw in lst: p = props.build(kind, kw, kind); p.location = loc; p.rotation_euler.z = R(rot); s = kw.get("scale"); p.scale = (s,)*3 if s else (1, 1, 1)

# ---------------------------------------------------------------- interiors
def studio(): sky("day"); c = mat("cyc", C.kw.get("color", (.35, .36, .38)), .9); floor_quad("f", -30, -30, 30, 30, c)
def gym():
    h = 7; w = surf("concrete_block_wall", 2.0, paint=(.62, .60, .52), rv=.8, depth=.008); room(-14, -9.5, 14, 7.2, h, w, surf("laminate_floor_02", 3.2, (.55, .36, .18), coat=.55, rv=.3), mat("gceil", (.22, .23, .25), .9), doors=[("w", 5, 2, 0, 2.2)], wains=mat("wain", (.05, .10, .22), .6, coat=.3)); lines = mat("court", (.75, .75, .72), .4, coat=.4)
    for x in (-9, 9): floor_quad("ln", x-.03, -9.5, x+.03, 7.2, lines, .002)
    floor_quad("ln", -14, -1.03, 14, -.97, lines, .002); torus("circle", 1.8, .03, (0, -1, .001), mat("court2", (.05, .10, .30), .4), rot=(0, 0, 0)).scale.z = .05
    for x in (-9.5, -4.7, 0, 4.7, 9.5):
        for y in (-6, 0, 5): cyl("hood", .3, .3, (x, y, h-.75), mat("hood", (.1, .1, .1), .5), r2=.12); ball("hb", .16, (x, y, h-.9), mat("hbulb", kelvin(4300), .4, emit=0 if C.kw.get("lights") == "off" else 18), seg=16); C.kw.get("lights") != "off" and light("SPOT", (x, y, h-.95), 420, kelvin(4200), .3, (x, y, 0), spot=125, name="highbay")
    for i in range(5): box("trussb", (28, .10, .14), (0, -7.5+i*3.4, h-.35), mat("truss", (.32, .33, .35), .5, .6))
    for x, s in ((-13.2, 1), (13.2, -1)): q = empty("hoop", (x, -1, 0)); q.rotation_euler.z = R(90*s); box("bb", (1.8, .04, 1.1), (0, 0, 3.4), mat("bboard", (.8, .82, .85), .2, coat=.5), q); torus("rimh", .23, .012, (0, -.35, 3.05), mat("rim", (.7, .15, .03), .4), q); box("armh", (.1, .8, .1), (0, .45, 3.4), mat("truss", (.32, .33, .35), .5, .6), q)
    if C.kw.get("fair", "yes") != "no":
        props_ = [("banner", (0, 6.95, 4.6), 0, dict(text=C.kw.get("banner", "HARLOW CREEK K-8 SCIENCE FAIR"), w=9.4, h=1.0, size=.46))]; T = [("FERNS & FEELINGS", "forest"), ("ROOTS", "olive"), ("MOLD: FRIEND?", "purple"), ("MAGNETS!", "crimson"), ("OUR SUN", "orange"), ("SLIME LAB", "teal"), ("WHY DO BEES", "mustard"), ("TORNADO", "navy")]; rng = random.Random(3); i = 0
        for y in (2.0, 4.9):
            for x in (-6.6, -3.95, -1.32, 1.32, 3.95, 6.6):
                props_.append(("foldingtable", (x, y, 0), 0, dict(cloth=rng.choice(["navy", "white", "crimson", "forest", "charcoal"]) if y > 3 or abs(x) > 2 else None)))
                if y > 3 or abs(x) > 2: t = T[i % len(T)]; i += 1; props_ += [("trifold", (x, y+.18, .74), 0, dict(title=t[0], accent=t[1])), (rng.choice(["plant", "chemistry", "microscope", "circuit", "burner"]), (x-.5, y-.12, .74), rng.uniform(-30, 30), {}), (rng.choice(["cup", "notebook", "radio"]), (x+.5, y-.15, .74), 20, {})]
        extra_props([(a, b, c, {k: v for k, v in d.items() if v is not None}) for a, b, c, d in props_])
        for x in range(-13, 14): cyl("bunting", .12, .004, (x, 6.9-.0, 3.4+.12*math.cos(x*2.1)), mat("bun"+str(x % 3), ["crimson", "gold", "navy"][x % 3], .8), axis="Y", seg=3, bev=0)
    bleachers_unit(10.8, 3.2, 90) if C.kw.get("bleachers") else None
def bleachers_unit(x, y, rot, n=6, L=7):
    e = empty("bl", (x, y, 0)); e.rotation_euler.z = R(rot); w = surf("oak_wood_planks", 1.4, (.5, .33, .18)); st = mat("legs", (.25, .25, .27), .4, .9)
    for i in range(n): box("seat", (L, .28, .04), (0, i*.62, .42+i*.36), w, e); box("foot", (L, .30, .03), (0, i*.62-.33, .12+i*.36), w, e); [box("sup", (.05, .05, .42+i*.36), (a, i*.62, (.42+i*.36)/2), st, e, 0) for a in (-L*.48, -L*.24, 0, L*.24, L*.48)]
def bleachers():
    h = 5; room(-6, -5, 6, 4.4, h, surf("concrete_block_wall", 2.0, paint=(.40, .39, .34), rv=.8, depth=.008), surf("laminate_floor_02", 3.2, (.55, .36, .18), rv=.35), mat("gceil", (.12, .12, .13), .9)); w = surf("oak_wood_planks", 1.4, (.5, .33, .18)); st = mat("legs", (.2, .2, .22), .4, .9)
    for i in range(5): z = 3.5-i*.36; y = 3.2-i*.62; box("seat", (11, .28, .04), (0, y, z), w); box("foot", (11, .30, .03), (0, y-.33, z-.3), w); [box("sup", (.06, .06, z), (a, y, z/2), st, bev=0) for a in (-5, -2.9, 2.9, 5)]
    for a in (-5, 5): tube("brace", [(a, 3.2, .1), (a, -1, 3.2)], .02, st, smooth=False)
    for i in range(5): light("AREA", (0, 3.35-i*.62, 3.62-i*.36), 24, kelvin(4000), 9, (0, 1.2-i*.62, 0), size_y=.12, name="slats")
    extra_props([("box", (-3.6, 2.2, 0), 20, {}), ("ball", (3.4, 1.8, 0), 0, {}), ("wetfloor", (4.2, -.6, 0), 30, {}), ("box", (-3.9, 1.2, 0), -10, {})])
def classroom():
    h = 3; room(-4.6, -4.6, 4.6, 4, h, surf("painted_plaster_wall", 2.5, (.72, .70, .60), tint=(1.0, .97, .86)), surf("linoleum_brown", 2, (.45, .38, .28), coat=.3, rv=.35), windows=[("w", -2.4, 1.5, .95, 1.5), ("w", -.2, 1.5, .95, 1.5), ("w", 2, 1.5, .95, 1.5)], doors=[("e", -3.2, .95, 0, 2.1)], wains=mat("wain2", (.30, .42, .40), .6))
    ceiling((-2.2, 2.2), (-2.4, .3, 2.8), h, 55, 4300); extra_props([("whiteboard", (0, -4.50, 1.55), 180, dict(text=C.kw.get("board", "SEISMIC WAVES|P = push   S = shake"), size=.17))])
    for r_ in range(3):
        for c in range(4):
            x, y = -2.4+c*1.6, .1+r_*1.35-.55*0; 
            if (c, r_) == (3, 2): continue
            model("SchoolDesk_01", (x, y-.62, 0), 0); model("SchoolChair_01", (x, y+.08, 0), 0, .92)
            if (c+r_) % 2: extra_props([("notebook", (x-.1, y-.62, .74), 12, dict(color=["teal", "crimson", "mustard", "navy"][(c+r_) % 4]))])
    model("metal_office_desk", (-2.5, -3.2, 0), 180); extra_props([("apple", (-2.0, -3.1, .79), 0, {}), ("binder", (-2.9, -3.2, .79), 20, {}), ("mug", (-3.2, -3.0, .79), 0, dict(scale=.6))]); wall_clock(1.9, -4.56, 2.5, 180)
    for i, (t, c, k) in enumerate((("ROCKS|ROCK", "cream", "crimson"), ("PLATE|TECTONICS", "sky", "navy"), ("BE CURIOUS", "mustard", "navy"), ("SAFETY|FIRST!", "white", "crimson"), ("THE|WATER|CYCLE", "mint", "navy"))): extra_props([("poster", (-3.4+i*1.65, 3.93, 1.75+.1*(i % 2)), 0, dict(text=t, color=c, ink=k, w=.75, h=1.0, size=.11))])
    model("steel_frame_shelves_01", (3.9, 3.6, 0), 0); model("wooden_display_shelves_01", (-3.9, 3.7, 0), 0); extra_props([("microscope", (3.7, 3.55, 1.05), 15, {}), ("chemistry", (4.1, 3.55, 1.05), 0, {}), ("plant", (-3.9, 3.65, .82), 0, {}), ("rock", (-3.6, 3.65, .82), 0, dict(scale=2.5)), ("volcano", (3.9, 3.55, 1.65), 0, dict(size=.4, glow=0))])
def lockers(x0, x1, y, rot=0, col="teal"):
    m = mat("locker"+col, col, .42, .3, coat=.3); dk = mat("slot", (.02, .02, .02), .8); n = int((x1-x0)/.38); s = 1 if rot == 0 else -1
    box("lbody", (x1-x0, .36, 1.75), ((x0+x1)/2, y+s*.18, .975), m); box("lbase", (x1-x0, .34, .1), ((x0+x1)/2, y+s*.19, .05), dk)
    for i in range(n): x = x0+(i+.5)*(x1-x0)/n; box("ldoor", ((x1-x0)/n-.012, .02, 1.70), (x, y-s*.008, .975), m, bev=.005); [box("vent", (.18, .004, .010), (x, y-s*.019, 1.62-j*.03), dk, bev=0) for j in range(3)]; box("handle", (.02, .02, .11), (x+.12, y-s*.024, 1.0), mat("alu", "silver", .3, 1))
def hallway():
    h = 3; room(-10, -1.75, 10, 1.75, h, surf("painted_plaster_wall", 2.5, (.70, .67, .56), tint=(1, .96, .84)), surf("floor_tiles_06", 2.4, (.55, .52, .45), coat=.5, rv=.25), windows=[("e", 0, 1.8, .6, 1.8)], doors=[("n", -5.5, .95, 0, 2.1), ("n", 5.5, .95, 0, 2.1), ("s", 0, .95, 0, 2.1), ("s", -7.5, .95, 0, 2.1), ("s", 7.5, .95, 0, 2.1)]); ceiling((-8, -4, 0, 4, 8), (0,), h, 60, 4200, (.4, 1.2))
    for a, b in ((-9.8, -6.3), (-4.7, 4.7), (6.3, 9.8)): lockers(a, b, 1.38)
    for a, b in ((-6.7, -.8), (.8, 6.7)): lockers(a, b, -1.38, 180)
    extra_props([("poster", (0, 1.72, 2.35), 0, dict(text=C.kw.get("poster", "SCIENCE FAIR TONIGHT!"), color="mustard", ink="navy", w=1.9, h=.5, size=.17)), ("firealarm", (5.0, 1.72, 1.9), 0, {}), ("trash", (-.0, -1.45, 0), 0, dict(scale=.7)) if C.kw.get("trash") else ("wetfloor", (-7.2, -.9, 0), 25, {})])
def bathroom():
    room(-2.1, -2.7, 2.1, 1.6, 2.8, surf("long_white_tiles", 1.2, (.75, .77, .76), rv=.25, coat=.3), surf("interior_tiles", 1.4, (.5, .5, .5), rv=.3), doors=[("e", -1.8, .9, 0, 2.1)]); ceiling((0,), (0,), 2.8, 90, 4600); po = mat("porcelain", (.85, .85, .83), .12, coat=.8)
    box("counter", (3.2, .55, .06), (0, 1.3, .85), po); box("mirror", (3.0, .02, 1.1), (0, 1.585, 1.6), mat("mirror", (.9, .92, .93), .02, 1), bev=0)
    for x in (-.9, 0, .9): cyl("sink", .2, .1, (x, 1.25, .86), po, r2=.24); tube("tap", [(x, 1.5, .88), (x, 1.5, 1.05), (x, 1.36, 1.06), (x, 1.34, 1.0)], .012, mat("chrome", "silver", .12, 1))
    for i in range(2): box("stall", (.04, 1.4, 1.8), (-2.0+i*1.0+.9, -2.0, 1.1), mat("stall", (.12, .28, .30), .5))
def library():
    room(-5.2, -4.4, 5.2, 4.2, 3.2, surf("painted_plaster_wall", 2.5, (.7, .66, .55)), surf("dirty_carpet", 2, (.25, .22, .2)), windows=[("e", 0, 2, .9, 1.6), ("e", 2.5, 1.6, .9, 1.6)], doors=[("w", -3, .95, 0, 2.1)]); ceiling((-2.5, 2.5), (-2, 1.5), 3.2, 60, 3800); rng = random.Random(8)
    for x in (-3.8, -2.35, -.9, .55, 2.0): model("wooden_bookshelf_worn", (x, 3.85, 0), 0); [shelf_of_books(x, 3.7, z, 1.15, 0, rng=rng) for z in (.42, .80, 1.18, 1.56)]
    model("dining_table", (0, .1, 0), 0, .9); [model("dining_chair_02", (x, y, 0), r) for x, y, r in ((-.6, 1.0, 0), (.6, 1.0, 0), (-.6, -.8, 180), (.6, -.8, 180))]; extra_props([("binder", (-.4, .2, .79), 10, {}), ("notebook", (.3, .1, .79), -20, {}), ("lamp", (.95, .35, .78), 160, {})])
def kitchen():
    h = 2.75; cab = surf("oak_wood_planks", 1.1, (.45, .28, .15)) if C.kw.get("style") != "white" else mat("cabw", (.75, .74, .70), .4); room(-3.5, -3.6, 3.5, 2.8, h, surf("painted_plaster_wall", 2.4, paint=C.kw.get("wall", (.70, .62, .44)), rv=.8, depth=.004), surf("floor_tiles_06", 1.8, (.6, .5, .4), coat=.3, rv=.35), windows=[("n", -.9, 1.4, 1.1, 1.1)], doors=[("w", 1.4, .95, 0, 2.05), ("e", -2.4, .95, 0, 2.05)]); top = mat("counter", (.12, .11, .11), .2, coat=.5, noise=.4)
    for x, w in ((-1.6, 2.4), (.15, 1.0)): box("base", (w, .58, .86), (x, 2.48, .45), cab); box("ctop", (w+.02, .64, .04), (x, 2.46, .90), top); n = round(w/.5); [(box("kd", (w/n-.02, .02, .68), (x-w/2+(i+.5)*w/n, 2.18, .46), cab, bev=.008), cyl("kh", .012, .02, (x-w/2+(i+.5)*w/n+.15, 2.16, .72), mat("brass", "brass", .3, 1), axis="Y")) for i in range(n)]
    for x, w in ((-2.7, 1.5), (.55, 1.2), (2.3, 1.6)): box("upper", (w, .33, .7), (x, 2.62, 1.95), cab); n = round(w/.45); [box("ud", (w/n-.02, .02, .64), (x-w/2+(i+.5)*w/n, 2.445, 1.95), cab, bev=.008) for i in range(n)]
    model("electric_stove", (1.22, 2.42, 0), 0, 1.03); fr = mat("fridge", (.62, .72, .66), .25, coat=.6); box("fr", (.75, .68, 1.75), (2.75, 2.42, .9), fr, bev=.04); box("frd", (.72, .03, .02), (2.75, 2.075, 1.28), mat("slot", (.02, .02, .02), .8)); [tube("frh", [(2.44, 2.06, z), (2.42, 2.02, z+.05), (2.42, 2.02, z+.30), (2.44, 2.06, z+.35)], .011, mat("alu", "silver", .3, 1)) for z in (.85, 1.35)]
    for i in range(6): box("magnet", (U(.06, .16), .002, U(.08, .18)), (2.55+U(0, .4), 2.075, 1.35+U(0, .3)), mat("mag"+str(i), ["cream", "sky", "pink", "yellow", "mint", "white"][i], .7), bev=0)
    model("vintage_microwave", (-2.4, 2.5, .92), 0, .62); extra_props([("teaset", (-1.1, 2.4, .92), 30, {}), ("mug", (.3, 2.4, .92), 0, dict(scale=.7)), ("plant", (-.6, 2.6, 1.10), 0, {})])
    model("wooden_table_02", (-.9, -.62, 0), 0, 1.0); [model("dining_chair_02", (x, .1, 0), 0, .97) for x in (-1.6, -.2)] if False else None
    model("dining_chair_02", (-1.6, .12, 0), 0, .95); model("dining_chair_02", (-.2, .12, 0), 0, .95); model("dining_chair_02", (-.9, -1.35, 0), 180, .95) if C.kw.get("chair3") else None
    extra_props([("mug", (-1.45, -.45, .80), 40, dict(scale=.6)), ("apple", (-.75, -.7, .80), 0, {}), ("apple", (-.85, -.62, .80), 70, {})]); wall_clock(1.25, 2.77, 2.45, 0); pendant(-.9, -.55, 1.85, 45 if C.tod in ("night", "evening", "dusk", "morning", "dawn") else 18, h=h)
def bed(x, y, w=1.1, L=2.0, cover="teal", rot=0):
    e = empty("bed", (x, y, 0)); e.rotation_euler.z = R(rot); wd = surf("dark_wood", 1.2, (.2, .11, .06)); box("frame", (w+.06, L+.06, .24), (0, 0, .22), wd, e); box("headb", (w+.08, .05, .95), (0, L/2+.03, .48), wd, e, .02); o = box("mattress", (w, L, .20), (0, 0, .40), mat("sheet", (.80, .78, .74), .9), e, .06); q = box("quilt", (w+.10, L*.70, .14), (0, -L*.15, .455), mat("quilt"+str(cover), cover, .95, bump=.8, bscale=16, noise=.15, sheen=.3), e, .06); q.modifiers["b"].segments = 5
    p = box("pillow", (w*.62, .34, .13), (0, L*.38, .55), mat("sheet", (.80, .78, .74), .9), e, .06); p.modifiers["b"].segments = 5; return e
def bedroom_m():
    room(-2.9, -3.2, 2.9, 2.2, 2.65, surf("painted_plaster_wall", 2.4, paint=C.kw.get("wall", (.42, .56, .58)), rv=.8, depth=.004), surf("laminate_floor_02", 2, (.5, .34, .2), rv=.45), windows=[("n", .15, 1.3, .95, 1.25)], doors=[("e", -1, .9, 0, 2.05)]); bed(-1.55, 1.05, 1.1, 2.0, "mustard"); model("painted_wooden_nightstand", (-.62, 1.75, 0), 0, .85); model("alarm_clock_01", (-.62, 1.62, .53), 0, 1.0)
    model("wooden_table_02", (1.55, 1.72, 0), 0, .92); model("dining_chair_02", (1.55, 1.12, 0), 180, .92); extra_props([("lamp", (2.0, 1.85, .73), 20, dict(power=22)), ("notebook", (1.45, 1.6, .73), 8, dict(color="crimson")), ("pencil", (1.62, 1.6, .73), 40, {}), ("microscope", (1.1, 1.8, .73), -20, dict(scale=.9)), ("ribbon", (2.86, .9, 1.55), -90, {})]); model("wooden_display_shelves_01", (2.62, .35, 0), -90, .95); shelf_of_books(2.62, .35, .86, .8, -90, rng=random.Random(5)); shelf_of_books(2.62, .35, .45, .8, -90, rng=random.Random(6))
    for i, (t, c, k) in enumerate((("9.5|OR|NOTHING", "cream", "crimson"), ("PLATES", "sky", "navy"), ("TO DO|win", "white", "charcoal"))): extra_props([("poster", (-2.86, .9-i*.95, 1.6), 90, dict(text=t, color=c, ink=k, w=.6, h=.8, size=.10))])
    for i in range(4): extra_props([("ribbon", (-2.25+i*.24, 2.17, 1.45), 0, dict(color=["blue", "blue", "crimson", "blue"][i]))])
    floor_quad("rug", -.7, -1.7, 1.5, .3, surf("fabric_pattern_05", 1.2, (.5, .2, .15)), .006)
    if C.tod in ("night", "evening", "dusk"): light("POINT", (1.85, 1.5, 1.2), 14, kelvin(2700), .06, name="desk")
def bedroom_t():
    room(-2.7, -3.2, 2.7, 2.2, 2.5, surf("weathered_plank_siding", 2.2, (.45, .38, .3), tint=(.72, .62, .50)), surf("old_wood_floor", 2, (.35, .22, .12)), windows=[("n", .9, 1.1, .95, 1.1)], doors=[("e", -1, .9, 0, 2.0)]); bed(-1.35, 1.05, 1.0, 2.0, "navy"); extra_props([("crate", (-.45, 1.75, 0), 90, dict(scale=.9))]); model("alarm_clock_01", (-.45, 1.7, .44), 0); model("cassette_player", (-.42, 1.95, .43), 10)
    model("Shelf_01", (2.2, 2.18, 0), 0, .9); rng = random.Random(12); [shelf_of_books(2.2, 2.03, z, .75, 0, rng=rng) for z in (.10, .92)]; [extra_props([(k, (x, 2.03, z), U(-20, 20), kw)]) for k, x, z, kw in (("radio", 2.2, .50, dict(scale=.7)), ("clock", 2.05, 1.32, {}), ("tapedeck", 2.4, 1.32, {}), ("alarm", 2.0, 1.62, {}))]
    for i, (x, z) in enumerate(((-2.0, 1.75), (-1.5, 1.95), (-.95, 1.7), (-.4, 2.0), (.05, 1.75))): wall_clock(x, 2.17, z)
    extra_props([("poster", (-2.66, .3, 1.5), 90, dict(text="LOUD|IS A|SCIENCE", color="charcoal", ink="orange", w=.6, h=.85, size=.10)), ("box", (2.2, .6, 0), 15, {}), ("backpack", (1.4, .6, 0), -30, dict(color="olive"))]); floor_quad("rug", -.4, -1.5, 1.6, .2, surf("dirty_carpet", 1.6, (.3, .2, .16)), .006)
    if C.tod in ("night", "evening", "dusk"): light("POINT", (-.45, 1.6, .95), 10, kelvin(2500), .05, name="bedside")
def clock_wall(x0, x1, y, z0, z1, rng, rot=0, n=16):
    pts = []
    for _ in range(400):
        x, z, s = rng.uniform(x0, x1), rng.uniform(z0, z1), rng.uniform(.7, 1.5)
        if all(math.hypot(x-a, z-b) > .17*(s+c)+.02 for a, b, c in pts): pts.append((x, z, s))
        if len(pts) >= n: break
    for i, (x, z, s) in enumerate(pts):
        a = ["wall_clock", "wall_clock", "vintage_telephone_wall_clock"][i % 3]; p = (x, y, z) if rot in (0, 180) else (y, x, z)
        if a == "wall_clock": model("wall_clock", p, rot, s, ground=False)
        else: model("vintage_telephone_wall_clock", p, rot, .75*s, ground=False)
def shop():
    h = 2.9; rng = random.Random(21); room(-3.7, -3.8, 3.7, 2.9, h, surf("painted_plaster_wall", 2.4, (.42, .46, .38), tint=(.60, .66, .52)), surf("old_wood_floor", 2.2, (.33, .2, .11), coat=.15), windows=[("w", .6, 1.7, .9, 1.4), ("s", 1.2, 2.2, .8, 1.5)], doors=[("w", -1.4, .95, 0, 2.1), ("e", 1.7, .9, 0, 2.05)], wains=surf("dark_wood", 1.5, (.2, .11, .06)))
    clock_wall(-3.3, 3.3, 2.87, 1.45, 2.55, rng, 0, 15); clock_wall(-.8, 1.1, 3.67, 1.4, 2.5, rng, -90, 6); model("vintage_grandfather_clock_01", (-.35, 2.62, 0), 0, 1.0); model("metal_office_desk", (1.45, 2.25, 0), 0, .95); extra_props([("lamp", (.75, 2.45, .75), 20, dict(power=38)), ("radio", (2.05, 2.4, .75), -14, dict(scale=.9)), ("clock", (1.45, 2.42, .75), 6, {}), ("alarm", (1.15, 2.5, .75), 14, {}), ("toolbox", (2.55, 2.3, 0), 80, {}), ("screwdriver", (1.32, 2.05, .77), 0, {}), ("magnifier", (1.62, 2.02, .75), 30, {}), ("vise", (.62, 2.0, .75), 20, dict(scale=.6))])
    w = surf("dark_wood", 1.5, (.2, .11, .06)); box("counter", (2.0, .6, .95), (-1.3, 1.6, .475), w); box("ctop", (2.1, .7, .04), (-1.3, 1.6, .97), surf("wood_table_worn", 1.2, (.4, .25, .13), coat=.3)); model("CashRegister_01", (-1.95, 1.65, .99), 0, .75); extra_props([("clock", (-1.1, 1.7, .99), -8, {}), ("watch", (-.7, 1.5, 1.02), 0, {}), ("alarm", (-.8, 1.72, .99), 10, {})])
    model("Shelf_01", (-3.0, 2.88, 0), 0, 1.0); [extra_props([(rng.choice(["clock", "alarm", "tapedeck", "radio", "cassette"]), (-3.25+j*.42, 2.74, z), rng.uniform(-15, 15), dict(scale=.8))]) for z in (.10, .54, .98) for j in range(2)]
    dr = surf("oak_wood_planks", .9, (.45, .29, .16)); box("drw", (1.0, .45, 1.2), (3.42, -.9, .6), dr) if False else None; d = empty("drawers", (3.44, -.7, 0)); d.rotation_euler.z = R(-90); box("dbody", (1.5, .45, 1.25), (0, 0, .625), dr, d); [(box("dfront", (.235, .02, .185), (-.62+i*.248, -.23, .13+j*.2), dr, d, .006), ball("dk", .012, (-.62+i*.248, -.25, .13+j*.2), mat("brass", "brass", .3, 1), d, 10)) for i in range(6) for j in range(6)]
    pendant(1.3, 1.6, 1.95, 40, 2700, h); pendant(-1.3, 1.3, 2.0, 32, 2700, h); pendant(.2, -1.4, 2.1, 24, 2700, h); extra_props([("sign", (1.2, -3.72, 2.5), 180, dict(text="PRUITT CLOCK & RADIO", w=2.0, h=.3, size=.15, color="forest", ink="gold"))])
def workshop():
    h = 2.7; rng = random.Random(33); room(-3.1, -3.2, 3.1, 2.1, h, surf("weathered_plank_siding", 2.4, (.34, .26, .19), tint=(.42, .34, .27)), surf("old_wood_floor", 2, (.25, .16, .09), tint=(.6, .55, .5))); top = surf("wood_table_worn", 1.4, (.36, .22, .12)); box("btop", (2.6, .78, .07), (0, 1.62, .84), top, bev=.01); st = surf("dark_wood", 1.2, (.2, .11, .06)); [box("bleg", (.10, .10, .8), (x, y, .4), st) for x in (-1.2, 1.2) for y in (1.3, 1.93)]; box("bshelf", (2.4, .6, .04), (0, 1.62, .25), st)
    model("desk_lamp_arm_01", (.92, 1.86, .875), 200, .62); L = light("SPOT", (.42, 1.62, 1.62), float(C.kw.get("lamp", 13)), kelvin(3000), .04, (0, 1.42, .87), spot=95, name="benchlamp"); light("AREA", (-2.2, -1.5, 2.4), 5, kelvin(9000), 1.5, (0, 1, 1), name="moon")
    extra_props([("vise", (-1.05, 1.42, .875), 25, dict(scale=.7)), ("clock", (-.72, 1.86, .875), 12, {}), ("alarm", (.60, 1.9, .875), -15, {}), ("screwdriver", (-.35, 1.72, .88), 0, {}), ("pliers", (.35, 1.75, .88), 0, {}), ("toolbox", (-.6, 1.6, .27), 10, {}), ("box", (.6, 1.6, .27), 0, dict(scale=.8)), ("notebook", (-.40, 1.42, .875), 15, dict(color="brown", text=" ")), ("pencil", (-.36, 1.30, .876), 20, {})]); clock_wall(-3.0, -.75, 2.07, 1.35, 2.4, rng, 0, 7); clock_wall(.8, 3.0, 2.07, 1.35, 2.4, rng, 0, 6); model("vintage_grandfather_clock_01", (-2.3, 1.8, 0), 0)
    e = frame_photo(0, 2.075, 1.62, .30, .22, col="sepia" if False else "tan"); person_shape(empty("ph1", (0, -.014, 0), e), -.05, -.04, .30, "mustard"); person_shape(empty("ph2", (0, -.014, 0), e), .05, -.04, .30, "forest")
def garage():
    room(-3.4, -3.5, 3.4, 2.9, 2.7, surf("grey_plaster_02", 2.4, (.55, .54, .5)), surf("concrete_floor_worn_001", 2.6, (.4, .4, .4)), windows=[("e", 0, .9, 1.4, .7)], doors=[("w", -1, .9, 0, 2.05)]); gd = surf("wooden_garage_door", 2.4, (.6, .58, .52)); box("gdoor", (4.8, .08, 2.2), (0, -3.42, 1.1), gd); ceiling((0,), (0,), 2.7, 55, 3600)
    for x in (-2.3, -1.1, 1.4): model("steel_frame_shelves_01", (x, 2.55, 0), 0, 1.0)
    rng = random.Random(4); [extra_props([(rng.choice(["box", "crate_plastic", "toolbox", "suitcase", "box", "radio"]), (x+dx, 2.5, z), rng.uniform(-12, 12), dict(scale=.8))]) for x in (-2.3, -1.1, 1.4) for z in (.12, .62, 1.12, 1.62) for dx in (-.25, .27) if rng.random() < .85]; extra_props([("bike", (-2.6, .4, 0), 80, dict(color="teal")), ("ladder", (2.95, 1.2, 0), 80, {}), ("ball", (2.6, .3, 0), 0, {}), ("trashbag", (2.7, 2.2, 0), 0, {})]); model("wooden_table_02", (.1, 2.4, 0), 0)
def diner():
    room(-4.2, -3.2, 4.2, 2.9, 2.9, surf("painted_plaster_wall", 2.4, (.66, .60, .45)), mat("check", (.5, .5, .48), .2, coat=.6) if False else surf("floor_tiles_06", 1.6, (.6, .58, .5), coat=.5, rv=.25), windows=[("n", -2.3, 2.0, .95, 1.4), ("n", .0, 2.0, .95, 1.4), ("n", 2.3, 2.0, .95, 1.4)], doors=[("e", -1.5, .95, 0, 2.1)], wains=mat("wainr", (.42, .04, .04), .3, coat=.6)); v = surf("fabric_leather_01", .9, paint=(.45, .03, .03), rv=.35, coat=.35)
    for x in (-2.4, 0, 2.4):
        t = box("tt", (.80, 1.25, .04), (x, 1.85, .74), mat("formica", (.75, .73, .68), .2, coat=.5)); cyl("tp", .04, .72, (x, 1.7, .36), mat("chrome", "silver", .12, 1))
        for s in (-1, 1): box("seat", (.52, 1.25, .42), (x+s*.78, 1.95, .24), v, bev=.04); box("back", (.14, 1.25, .75), (x+s*1.0, 1.95, .75), v, bev=.05)
        extra_props([("mug", (x-.2, 1.5, .76), 20, dict(scale=.55)), ("mug", (x+.2, 1.75, .76), 200, dict(scale=.55))]); pendant(x, 1.7, 1.85, 22, 2800, 2.9)
    for x in range(5): model("bar_chair_round_01", (-2.4+x*1.2, -2.0, 0), 0)
    box("bar", (7, .6, 1.05), (0, -2.85, .52), v); box("bart", (7.1, .7, .04), (0, -2.8, 1.07), mat("formica", (.75, .73, .68), .2, coat=.5))
def stage():
    room(-9, -9, 9, 4.2, 6, mat("bwallk", (.03, .03, .035), .9), surf("oak_wood_planks", 2.5, (.4, .25, .13), coat=.4)); cu = mat("curtain", (.28, .015, .02), .85, sheen=.6); V = []; n = 180
    for i in range(n+1): x = -9+18*i/n; y = 3.4+.16*math.sin(i*.9); V += [(x, y, 0), (x, y, 6)]
    mesh("cur", V, [(2*i, 2*i+2, 2*i+3, 2*i+1) for i in range(n)], cu, smooth=True); light("SPOT", (-4, -7, 5.5), 900, kelvin(4500), .2, (0, .6, 1), spot=26); light("SPOT", (4, -7, 5.5), 700, kelvin(3600), .2, (0, .6, 1), spot=30); light("AREA", (0, 2.6, 5), 160, kelvin(8000), 6, (0, 0, 1)); st = mat("chrome", "silver", .12, 1); cyl("ms", .008, 1.4, (0, .2, .7), st); cyl("mb", .13, .02, (0, .2, .01), mat("legs", (.2, .2, .22), .4, .9)); ball("mic", .03, (0, .2, 1.42), st)

# ---------------------------------------------------------------- exteriors
def ground(x0, y0, x1, y1, m, amp=0, n=60, z=0, f=None):
    V, F = [], []; from mathutils import noise
    for i in range(n+1):
        for j in range(n+1): x, y = x0+(x1-x0)*i/n, y0+(y1-y0)*j/n; V.append((x, y, z+(f(x, y) if f else amp*noise.noise(Vector((x*.12, y*.12, 0))))))
    for i in range(n):
        for j in range(n): a = i*(n+1)+j; F.append((a, a+n+1, a+n+2, a+1))
    return mesh("ground", V, F, m, smooth=True)
def _wood(q, c):
    """tall streaks of light and dark that read as trunks and foliage out of focus"""
    m = mat("tline%d" % q, c, .95); t = m.node_tree; b = kit.bsdf(m)
    if not b.inputs["Base Color"].links:
        N = t.nodes.new; L = t.links.new; tc = N("ShaderNodeTexCoord"); v = None
        for k, (sc, lo, hi) in enumerate((((1.5, 1.5, .12), .35, .65), ((.7, .7, .9), .3, .7))):
            mp = N("ShaderNodeMapping"); mp.inputs["Scale"].default_value = sc; L(tc.outputs["Object"], mp.inputs[0]); n = N("ShaderNodeTexNoise"); n.inputs["Detail"].default_value = 5; n.inputs["Scale"].default_value = 1; L(mp.outputs[0], n.inputs["Vector"]); r = N("ShaderNodeMapRange"); r.inputs[1].default_value = lo; r.inputs[2].default_value = hi; r.inputs[3].default_value = .15; r.inputs[4].default_value = 1.9; L(n.outputs[0], r.inputs[0]); x = N("ShaderNodeVectorMath"); x.operation = "SCALE"; x.inputs[0].default_value = c
            if v: L(v, x.inputs[0])
            L(r.outputs[0], x.inputs[3]); v = x.outputs[0]
        L(v, b.inputs["Base Color"])
    return m
def treeline(r=34, h=7.5, z=0, seed=2):
    """distant wood that closes the horizon"""
    rng = random.Random(seed); from mathutils import noise
    for q, (rr, hh, c) in enumerate(((r, h, (.012, .017, .007)), (r*1.35, h*1.55, (.026, .034, .022)))):
        n = 420; V = []; F = []
        for i in range(n): a = 6.2832*i/n; k = hh*(.62+.30*abs(noise.noise(Vector((math.cos(a)*9, math.sin(a)*9, q*5))))+.22*noise.noise(Vector((math.cos(a)*40, math.sin(a)*40, q)))+.05*rng.random()); V += [(rr*math.cos(a), rr*math.sin(a), z-1), (rr*math.cos(a), rr*math.sin(a), z+k)]; j = (i+1) % n; F.append((2*i, 2*j, 2*j+1, 2*i+1))
        mesh("treeline", V, F, _wood(q, c))["veg"] = 1

def _src(a, want=None):
    r = model(a)
    if not r: return []
    o = [c for c in r.children if not want or want(c)]; r.location.z = -500; return o
def grass(rects, dens=1.0, h=(.7, 1.2), avoid=None):
    """tiles of baked grass, density falls off away from the action"""
    r = model("grass_medium_01")
    if not r: return
    src = [o for o in r.children if (o.dimensions.x > .1 or o.dimensions.y > .1)]; D = kit.DETAIL*dens; rng = random.Random(7); T = {}
    for o in list(r.children): o.hide_render = o.hide_viewport = True
    for q, n in ((0, 330), (1, 150), (2, 60)): T[q] = [scatter_tile(src, int(n*D), 2, 2, h[0]*(1+.25*q), h[1]*(1+.3*q), 7, -.01, rng) for _ in range(3)]
    for m in {sl.material for o in src for sl in o.material_slots if sl.material and not sl.material.get("lit")}:      # the scan is darker than the lawn textures
        m["lit"] = 1; t = m.node_tree
        for l in [l for l in t.links if l.to_node.type == "BSDF_PRINCIPLED" and l.to_socket.name == "Base Color"]: x = t.nodes.new("ShaderNodeVectorMath"); x.operation = "MULTIPLY"; x.inputs[1].default_value = (1.5, 1.75, 1.2); a, b = l.from_socket, l.to_socket; t.links.new(a, x.inputs[0]); t.links.new(x.outputs[0], b)
    for x0, y0, x1, y1 in rects:
        for i in range(int(math.ceil((x1-x0)/2))):
            for j in range(int(math.ceil((y1-y0)/2))):
                x, y = x0+i*2, y0+j*2; d = math.hypot(x+1, y+1)
                if avoid and avoid(x+1, y+1): continue
                if d > 26: continue
                o = link(bpy.data.objects.new("grass", rng.choice(T[0 if d < 7 else 1 if d < 14 else 2]))); o.location = (x, y, 0); o["veg"] = 1
def plant(a, pts, smin, smax, seed=1, want=None):
    rng = random.Random(seed); r = model(a, (0, 0, -300))
    if not r: return
    src = [o for o in r.children if not want or want(o)] or list(r.children)
    for o in r.children: o.hide_render = o.hide_viewport = True
    for p in pts: s = rng.choice(src); k = rng.uniform(smin, smax); o = link(bpy.data.objects.new("plant", s.data)); o.location = (p[0], p[1], p[2] if len(p) > 2 else 0); o.rotation_euler.z = rng.uniform(0, 6.28); o.scale = (k, k, k*rng.uniform(.92, 1.1)); o["veg"] = 1
def trees(pts, k=(1.3, 1.8), seed=1): a = [p for i, p in enumerate(pts) if i % 2]; b = [p for i, p in enumerate(pts) if i % 2 == 0]; W = lambda o: o.dimensions.z > 1.2; plant("tree_small_02", a, *k, seed, W); plant("island_tree_02", b, k[0]*1.15, k[1]*1.15, seed+1, W)
def ring(n, r0, r1, seed, a0=0, a1=360, keep=None): rng = random.Random(seed); P = [(rng.uniform(r0, r1)*math.cos(a), rng.uniform(r0, r1)*math.sin(a)) for a in (R(rng.uniform(a0, a1)) for _ in range(n))]; return [p for p in P if not keep or keep(*p)]
def lit_window():
    """a dim interior seen through glass: shelves and objects in warm light instead of a white sheet"""
    m = bpy.data.materials.get("wlit")
    if m: return m
    m = bpy.data.materials.new("wlit"); t = kit.nodes(m); b = kit.bsdf(m); N = t.nodes.new; L = t.links.new; tc = N("ShaderNodeTexCoord"); g = N("ShaderNodeMapping"); g.inputs["Rotation"].default_value = (R(90), 0, 0); L(tc.outputs["Object"], g.inputs[0]); k = N("ShaderNodeTexBrick"); k.inputs["Scale"].default_value = 1; k.inputs["Brick Width"].default_value = .17; k.inputs["Row Height"].default_value = .46; k.inputs["Mortar Size"].default_value = .02; k.inputs["Color1"].default_value = (.10, .045, .018, 1); k.inputs["Color2"].default_value = (.95, .52, .22, 1); k.inputs["Mortar"].default_value = (.06, .03, .012, 1); L(g.outputs[0], k.inputs["Vector"])
    L(k.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = .42; b.inputs["Base Color"].default_value = (.02, .02, .02, 1); b.inputs["Roughness"].default_value = .08; return m
def building(x0, x1, y, h, m, wins, trim, depth=6, roof=None): 
    """front wall with real openings; wins: (cx, w, sill, h, lit)"""
    xs = x0
    for cx, w, s, hh, lit in sorted(wins):
        a, b = cx-w/2, cx+w/2; box("bw", (a-xs, .3, h), ((a+xs)/2, y+.15, h/2), m, bev=0); s > .02 and box("bw", (w, .3, s), (cx, y+.15, s/2), m, bev=0); box("bw", (w, .3, h-s-hh), (cx, y+.15, (h+s+hh)/2), m, bev=0)
        for sz, l in (((w+.12, .08, .07), (cx, y-.02, s+hh+.03)), ((w+.16, .12, .06), (cx, y-.03, s-.03)), ((.06, .08, hh), (a-.03, y-.02, s+hh/2)), ((.06, .08, hh), (b+.03, y-.02, s+hh/2)), ((.04, .06, hh), (cx, y+.08, s+hh/2)), ((w, .06, .04), (cx, y+.08, s+hh*.55))): s < .02 and sz[2] == .06 or box("tr", sz, l, trim, bev=.004)
        night = C.tod in ("night", "dusk", "moonrise", "evening"); g = lit_window() if lit and night else mat("wdark", (.03, .04, .05), .05, coat=1); box("gl", (w, .02, hh), (cx, y+.14, s+hh/2), g, bev=0); lit and night and light("AREA", (cx, y-.1, s+hh/2), 16*w, kelvin(2900), w, (cx, y-3, 0), size_y=hh, name="winspill"); xs = b
    box("bw", (x1-xs, .3, h), ((x1+xs)/2, y+.15, h/2), m, bev=0); box("bb", (x1-x0, depth, h), ((x0+x1)/2, y+.32+depth/2, h/2), m, bev=0); box("cap", (x1-x0+.3, depth+.5, .22), ((x0+x1)/2, y+depth/2+.1, h+.1), roof or trim)
def school():
    sky(C.tod); g = surf("concrete_pavement_02", 2.4, (.48, .47, .44)); floor_quad("walk", -40, -3.2, 40, 4.6, g, .001); ground(-60, -40, 60, 60, surf("leafy_grass", 3, (.10, .14, .05), tint=(.27, .44, .15)), z=-.02, n=20); floor_quad("road", -60, -16, 60, -6.5, surf("asphalt_02", 3, (.09, .09, .09)), .0); box("kerb", (120, .16, .14), (0, -6.4, .03), g)
    br = surf("red_brick_03", 2.2, (.34, .13, .08)); tr = mat("stone", (.66, .62, .53), .8, bump=.2); W = [(x, 1.7, 1.1, 1.7, True) for x in (-21, -18, -15, -12, -9, -6, 6, 9, 12, 15, 18, 21)]; building(-24, 24, 6.4, 4.4, br, W+[(0, 3.6, .30, 2.6, True)], tr)
    for i in range(2): box("step", (6-i*.6, 1.6-i*.7, .15), (0, 5.5+i*.35, .075+i*.15), g)
    for x in (-2.35, 2.35): box("pil", (.4, .4, 3.4), (x, 5.9, 1.7), tr)
    box("lintel", (5.6, .5, .5), (0, 5.95, 3.55), tr); text(C.kw.get("name", "HARLOW CREEK K-8 SCHOOL"), .34, (0, 5.68, 3.55), mat("bronze", (.10, .07, .04), .4, .8), extrude=.02); [box("door", (.85, .05, 2.5), (x, 6.44, 1.55), mat("sdoor", (.06, .16, .22), .4, coat=.4)) for x in (-.9, 0, .9)]
    st = mat("chrome", "silver", .2, 1); [tube("rack", [(-3.4+i*.55, 1.5, 0), (-3.4+i*.55, 1.5, .62), (-3.4+i*.55, 2.1, .62), (-3.4+i*.55, 2.1, 0)], .022, st, smooth=False) for i in range(6)]; extra_props([("bike", (-3.1, 1.75, 0), 88, dict(color="navy")), ("bike", (-1.45, 1.75, 0), 92, dict(color="forest")), ("bench", (4.6, 3.4, 0), 0, {}), ("trash", (6.0, 3.3, 0), 0, dict(scale=.8))])
    pole = mat("alu", "silver", .3, 1); cyl("flag", .04, 7, (7.6, 2.4, 3.5), pole); model("street_lamp_01", (-7.5, -4.6, 0), 0); model("street_lamp_01", (8.5, -4.6, 0), 0); trees([(-12, 3.2), (-7.4, 3.4), (12, 3.6), (17, 3), (-18, 3), (-26, -20), (-14, -22), (-3, -21), (8, -22), (20, -20)], (1.2, 1.6), 3); grass([(-22, 4.6, -5, 6.4), (5, 4.6, 22, 6.4), (-20, -6, 20, -3.4)], .8, (.4, .7)); plant("shrub_03", [(x+U(-.2, .2), 5.95) for x in [i*.5-22 for i in range(34)]+[i*.5+5 for i in range(34)]], 1.8, 2.6, 5)
    if C.tod in ("night", "dusk", "evening"): [light("POINT", (x, -4.6, 3.7), 160, kelvin(2700), .12, name="street") for x in (-7.5, 8.5)]; light("AREA", (0, 5.6, 3.2), 90, kelvin(3200), 3, (0, 0, 0), size_y=.4, name="porch")
def fence():
    sky(C.tod); treeline(38, 8); ground(-40, -30, 40, 45, surf("leafy_grass", 3, (.10, .14, .05), tint=(.27, .44, .15)), z=-.015, n=20); floor_quad("court", -14, -14, 14, .6, surf("concrete_pavement_02", 2.4, (.48, .47, .44)), .001); w = mat("galv", (.42, .43, .44), .4, .9)
    for i in range(-7, 8): cyl("fp", .03, 2.0, (i*2.4+.8, 1.6, 1), w); 
    for i in range(-7, 7):
        if i == 0: continue
        x = i*2.4+.8; cyl("ft", .02, 2.4, (x+1.2, 1.6, 1.96), w, axis="X"); V, F = [], []
        for a in range(34):
            for s in (1, -1):
                k = len(V); x0 = (a/34)*2.4; V += [(x+x0, 1.6+.003*s, 0), (x+x0+.006, 1.6+.003*s, 0), (min(x+2.4, max(x, x+x0+s*1.1))+.006, 1.6+.003*s, 1.95), (min(x+2.4, max(x, x+x0+s*1.1)), 1.6+.003*s, 1.95)]; F.append((k, k+1, k+2, k+3))
        mesh("mesh", V, F, w)
    extra_props([("bench", (-3.6, .6, 0), 0, {}), ("trash", (4.6, .7, 0), 0, dict(scale=.8))]); model("painted_wooden_bench", (-6.5, .6, 0), 0); trees(ring(26, 7, 20, 5, 10, 170, lambda x, y: y > 5.5 and abs(x-2.4) > 1.4), (1.4, 2.0), 2); trees([(-13, -16), (-4, -19), (6, -18), (14, -15)], (1.3, 1.7), 6); grass([(-14, 1.8, 14, 9.8)], 1.1, (.8, 1.5), lambda x, y: abs(x-2.4) < 1.0); plant("shrub_04", ring(40, 5, 12, 9, 15, 165, lambda x, y: y > 3 and abs(x-2.4) > 1.2), 2.5, 4.5, 4)
def _forest(keep, seed=3, n=80, near=5.5, k=(1.5, 2.3)):
    keepg = keep; trees(ring(n, near, 24, seed, 0, 360, keep), k, seed); plant("fern_02", ring(int(110*kit.DETAIL), 2.6, 13, seed+4, 0, 360, keep), .7, 1.5, seed); plant("shrub_04", ring(int(70*kit.DETAIL), 4, 16, seed+5, 0, 360, keep), 2, 4.5, seed); plant("rock_moss_set_01", ring(12, 4, 14, seed+6, 0, 360, keep), .5, 1.1, seed, lambda o: o.dimensions.x < 2.5); plant("dry_branches_medium_01", ring(14, 2.0, 8, seed+7, 0, 360, keep), .8, 1.4, seed)
def woods():
    sky(C.tod); treeline(30, 9); path = lambda x, y: abs(y-.35*math.sin(x*.35)) > 1.55 and not (y < 0 and y > -7.5 and abs(x) < 4.5); ground(-40, -40, 40, 40, surf("forest_leaves_02", 2.6, (.16, .10, .05)), .25, f=lambda x, y: .0 if abs(y) < 2 else min(1, (abs(y)-2)/4)*.35*math.sin(x*.5+y*.3)); [floor_quad("path", x, .35*math.sin(x*.35)-.75, x+1.02, .35*math.sin(x*.35)+.75, surf("brown_mud_leaves_01", 2, (.12, .08, .05)), .004) for x in range(-30, 30)]; _forest(path, 5, 90, 3.4); model("dead_tree_trunk_02", (0, 1.7, -.15), 8, .8)
def crater_z(x, y): r = math.hypot(x, y); return -.62*(1-min(1, (r/1.35)**2)) if r < 1.35 else .20*math.exp(-((r-1.6)/.32)**2)
def clearing():
    sky(C.tod); treeline(30, 9); m = surf("forest_ground_04", 2.6, (.15, .12, .06), tint=(.50, .43, .33)); ground(-40, -40, 40, 40, m, z=-.03, n=16, f=lambda x, y: -.9 if math.hypot(x, y) < 5.5 else 0); ground(-7, -7, 7, 7, m, n=110, f=lambda x, y: crater_z(x, y)+(.02*math.sin(x*3+y*2)) if math.hypot(x, y) > .2 else crater_z(x, y)); burn = surf("brown_mud_leaves_01", 1.6, (.05, .035, .025), tint=(.35, .3, .28)); ground(-1.5, -1.5, 1.5, 1.5, burn, n=50, z=.012, f=lambda x, y: crater_z(x, y) if math.hypot(x, y) < 1.45 else -.5)
    keep = lambda x, y: math.hypot(x, y) > 5.2 and not (y < -3 and abs(x) < 3.2 and y > -10); _forest(keep, 11, 90, 6.2); model("dead_tree_trunk_02", (0, 3.4, -.1), -6, .85); grass([(-8, -6, 8, 8)], .7, (.7, 1.3), lambda x, y: math.hypot(x, y) < 2.6); rng = random.Random(3); plant("rock_09", [(r*math.cos(a), r*math.sin(a), crater_z(r*math.cos(a), r*math.sin(a))) for r, a in ((rng.uniform(1.0, 2.3), rng.uniform(0, 6.28)) for _ in range(36))], .8, 2.6, 2)
    if C.kw.get("meteor", "yes") not in ("no", "0", "off"): props_ = dict(size=.62, open=C.kw.get("open", ""), glow=float(C.kw.get("glow", 0))); extra_props([("meteor", (0, 0, -.62), 20, {k: v for k, v in props_.items() if v})])
def street():
    sky(C.tod); pv = surf("concrete_pavement_02", 2.2, (.45, .44, .41)); floor_quad("side", -50, -.6, 50, 4.2, pv, .13); box("kerb", (100, .16, .13), (0, -.65, .065), pv); floor_quad("road", -60, -9, 60, -.7, surf("asphalt_02", 3, (.08, .08, .08), rv=.6), 0); floor_quad("side2", -50, -14, 50, -9, pv, .13); [floor_quad("dash", x, -4.86, x+1.6, -4.74, mat("paint", (.65, .55, .2), .6), .004) for x in range(-40, 40, 4)]; tr = mat("stone", (.66, .62, .53), .8, bump=.2); M = [surf("red_brick_03", 2.2, (.34, .13, .08)), surf("painted_brick", 2.2, (.5, .5, .45)), surf("brick_wall_006", 2.2, (.4, .25, .17)), surf("yellow_plaster", 2.6, (.6, .48, .28))]; x = -27; names = {-9: "HARLOW HARDWARE", 0: C.kw.get("name", "PRUITT CLOCK & RADIO REPAIR"), 9: "CREEKSIDE DINER", 18: "FAIR FARES TRAVEL", -18: "BOOKS & BAIT"}
    for i in range(7):
        c = x+i*9; building(c-4.5, c+4.5, 4.2, 6.6+.7*(i % 3), M[i % 4], [(c-2.4, 2.9, .75, 1.9, True), (c+2.4, 2.9, .75, 1.9, True), (c, 1.0, .02, 2.45, True)], tr)
        for w in (-2.8, 0, 2.8): box("w2", (1.1, .06, 1.4), (c+w, 4.18, 5.0), mat("wlit", kelvin(2900), .1, emit=.9) if (i*7+int(w)) % 3 == 0 and C.tod == "night" else mat("wdark", (.03, .04, .05), .05, coat=1)); box("w2s", (1.25, .14, .07), (c+w, 4.14, 4.26), tr)
        if c in names: box("sign", (7.6, .10, .62), (c, 4.10, 3.35), mat("sg"+str(c), ["forest", "navy", "maroon", "charcoal", "teal"][i % 5], .5, coat=.3)); text(names[c], .36, (c, 4.03, 3.35), mat("gild", "gold", .35, .6), extrude=.012); a = box("awn", (7.6, 1.1, .05), (c, 3.62, 2.92), mat("aw"+str(i), ["crimson", "forest", "navy", "mustard"][i % 4], .85), rot=(18, 0, 0))
    for x in (-22, -13, -4.4, 4.6, 13.5, 22): model("street_lamp_01", (x, -.15, .13), 0); C.tod in ("night", "dusk", "evening", "moonrise") and light("POINT", (x, -.35, 3.75), 190, kelvin(2600), .12, name="street")
    model("covered_car", (-6.5, -1.95, 0), 90); model("covered_car", (10, -1.95, 0), 90); extra_props([("bench", (-2.8, 3.5, .13), 0, {}), ("trash", (3.4, 3.3, .13), 0, dict(scale=.8)), ("clock", (-2.4, 4.5, .9), 0, {}), ("alarm", (-1.9, 4.5, .9), 0, {})]); trees([(-9, .5, .13), (9.2, .5, .13), (18, .5, .13), (-18, .5, .13), (-24, -20), (-8, -21), (6, -22), (20, -20), (-15, -19), (13, -19)], (.95, 1.3), 4); building_far = [box("bf", (9, 5, 6+i % 3), (-27+i*9, -17, 3+(i % 3)/2), M[(i+2) % 4], bev=0) for i in range(7)]
def house():
    sky(C.tod); treeline(54, 10); ground(-60, -40, 60, 60, surf("leafy_grass", 3, (.10, .14, .05), tint=(.27, .44, .15)), z=-.02, n=20); pv = surf("concrete_pavement_02", 2.2, (.48, .47, .44)); floor_quad("path", -.7, -5, .7, 3.6, pv, .004); floor_quad("drive", 3.6, -6, 7.4, 4.6, pv, .004); floor_quad("side", -50, -7, 50, -5, pv, .003); floor_quad("road", -60, -14, 60, -7, surf("asphalt_02", 3, (.09, .09, .09)), 0); sd = surf("weathered_plank_siding", 2.4, (.55, .58, .55), tint=C.kw.get("tint", (.95, 1.0, .98))); tr = mat("trimw", (.80, .79, .75), .5); building(-5.5, 3.4, 4.6, 2.9, sd, [(-3.6, 1.6, .9, 1.4, True), (-1.6, 1.0, 1.1, 1.2, True), (0, 1.0, .20, 2.1, False), (2.0, 1.4, .9, 1.4, True)], tr, 7); building(3.4, 7.6, 4.8, 2.7, sd, [(5.5, 3.0, .02, 2.2, False)], tr, 6.5); gd = surf("wooden_garage_door", 2.2, (.7, .7, .66)); box("gdr", (3.0, .05, 2.2), (5.5, 4.86, 1.1), gd); box("fdoor", (.95, .05, 2.05), (0, 4.68, 1.24), mat("fdoor", C.kw.get("door", "crimson"), .35, coat=.5)); ball("knob", .035, (.36, 4.62, 1.2), mat("brass", "brass", .3, 1))
    rf = surf("grey_roof_tiles", 2, (.16, .16, .17)); [mesh("roof", [(a-.4, 4.0, z0), (b+.4, 4.0, z0), (b+.4, 8.2, z0+2.3), (a-.4, 8.2, z0+2.3), (a-.4, 12.4, z0), (b+.4, 12.4, z0)], [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2)], rf) for a, b, z0 in ((-5.5, 3.4, 2.95), (3.4, 7.6, 2.75))]; box("stoop", (2.0, 1.2, .18), (0, 4.0, .09), pv); [cyl("col", .06, 2.6, (x, 3.6, 1.45), tr) for x in (-.9, .9)]; box("porch", (2.4, 1.5, .1), (0, 4.0, 2.82), tr)
    trees([(-8.5, 2.5), (10.5, 3), (-12, 8), (13, 8), (-20, -18), (-9, -20), (3, -19), (14, -18), (-16, 6)], (1.4, 1.9), 8); grass([(-13, -4.8, -1, 4.4), (1, -4.8, 3.4, 4.4), (7.6, -4.8, 14, 4.4)], .9, (.35, .6)); plant("shrub_03", [(-5.2+i*.42, 4.15) for i in range(10)]+[(1.2+i*.4, 4.15) for i in range(5)], 1.8, 2.6, 5); extra_props([("bike", (4.1, 3.6, 0), 12, dict(color="teal"))])
    if C.tod in ("night", "dusk", "evening"): light("POINT", (.75, 4.4, 2.3), 45, kelvin(2700), .06, name="porch"); model("street_lamp_01", (-6, -5.2, 0), 0); light("POINT", (-6, -5.4, 3.75), 180, kelvin(2600), .12, name="street")
def roof():
    sky(C.tod); treeline(66, 10, -4.6); rf = surf("grey_roof_tiles", 1.6, (.16, .16, .17)); a = R(16); mesh("rf", [(-7, -5+2, -.9), (7, -3, -.9), (7, 1.2, .3), (-7, 1.2, .3), (-7, 5.5, -.95), (7, 5.5, -.95)], [(0, 1, 2, 3), (3, 2, 5, 4)], rf); box("chim", (.8, .6, 1.5), (3.6, 1.6, .6), surf("red_brick_03", 1.6, (.34, .13, .08))); ground(-70, -60, 70, 60, surf("leafy_grass", 3, (.10, .14, .05), tint=(.27, .44, .15)), z=-4.6, n=8); trees([(x, y, -4.6) for x, y in ring(46, 14, 46, 3, 0, 360)], (1.5, 2.3), 3); tr = mat("trimw", (.80, .79, .75), .5); rng = random.Random(4); [(box("hb", (8, 7, 3), (x, y, -3.1), mat("hs"+str(i % 4), ["cream", "sky", "tan", "white"][i % 4], .8), bev=0), mesh("hr", [(x-4.4, y-4, -1.6), (x+4.4, y-4, -1.6), (x+4.4, y, .2), (x-4.4, y, .2), (x-4.4, y+4, -1.6), (x+4.4, y+4, -1.6)], [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2)], rf)) for i, (x, y) in enumerate(((-16, 24), (0, 27), (16, 24), (-26, 6), (26, 6), (-16, -18), (2, -22), (18, -18)))]
def field():
    sky(C.tod); treeline(52, 9); ground(-90, -90, 90, 90, surf("leafy_grass", 3.4, (.10, .13, .05), tint=(.27, .44, .15)), .5, n=40, z=-.05, f=lambda x, y: .0 if math.hypot(x, y) < 9 else .5*math.sin(x*.09)*math.cos(y*.07)); grass([(-18, -10, 18, 18)], .9, (.8, 1.5)); trees([(x, 26+4*math.sin(x), 0) for x in range(-44, 46, 4)], (1.7, 2.6), 7); trees([(x, -30+3*math.sin(x)) for x in range(-40, 42, 7)], (1.6, 2.4), 9); st = surf("weathered_plank_siding", 1.4, (.4, .34, .28)); [(box("post", (.10, .10, 1.2), (x, 5.2, .6), st)) for x in range(-20, 22, 2)]; [box("rail", (42, .04, .11), (0, 5.14, z), st) for z in (.55, 1.0)]
def highway():
    sky(C.tod); treeline(85, 11); ground(-160, -90, 160, 90, surf("leafy_grass", 3.4, (.10, .13, .05), tint=(.27, .44, .15)), z=-.06, n=30, f=lambda x, y: 0 if abs(y) < 7 else .8*math.sin(x*.05)*math.cos(y*.05)*min(1, (abs(y)-7)/8)); floor_quad("road", -160, -4, 160, 4, surf("asphalt_02", 3, (.09, .09, .09)), .0); [floor_quad("dash", x, -.07, x+3, .07, mat("paint", (.65, .55, .2), .6), .004) for x in range(-150, 150, 9)]; [floor_quad("edge", -160, y-.06, 160, y+.06, mat("paintw", (.7, .7, .68), .6), .004) for y in (-3.6, 3.6)]; grass([(-22, 4, 22, 14), (-22, -14, 22, -4)], .7, (.8, 1.5)); trees([(x, 18+5*math.sin(x*.7)) for x in range(-60, 62, 5)], (1.7, 2.6), 7)
def park():
    sky(C.tod); treeline(40, 9); ground(-60, -50, 60, 60, surf("leafy_grass", 3, (.10, .14, .05), tint=(.27, .44, .15)), z=-.015, n=20); floor_quad("walk", -40, -1.15, 40, 1.15, surf("concrete_pavement_02", 2.4, (.48, .47, .44)), .002); grass([(-20, 1.2, 20, 11), (-14, -5.2, 14, -1.2)], 1, (.5, .9)); trees([(-14, 6), (-7, 8), (0, 6.5), (7, 8), (14, 6.5), (-10, 14), (3, 13), (11, 15), (-20, 11), (20, 11), (-11, -13), (4, -14), (15, -12)], (1.4, 2.0), 5); extra_props([("bench", (-2.5, 2.0, 0), 0, {}), ("bench", (4.5, 2.0, 0), 0, {})]); [model("street_lamp_01", (x, 1.7, 0), 0) for x in (-9, 1, 11)]; plant("shrub_04", [(x+U(-.3, .3), 11.6+U(-.3, .3)) for x in range(-20, 21)], 4, 6.5, 6)
def space():
    w = bpy.context.scene.world; t = kit.nodes(w); bg = next(n for n in t.nodes if n.type == "BACKGROUND"); N = t.nodes.new; tc = N("ShaderNodeTexCoord"); v = N("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 160; r = N("ShaderNodeMapRange"); r.inputs[1].default_value = .0; r.inputs[2].default_value = .055; r.inputs[3].default_value = 1; r.inputs[4].default_value = 0; L = t.links.new; L(tc.outputs["Generated"], v.inputs["Vector"]); L(v.outputs["Distance"], r.inputs[0]); L(r.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 1.6; s = light("SUN", (0, 0, 9), 4, (1, .96, .9), .005); s.rotation_euler = (R(55), 0, R(40))

def build(env, tod, kw):
    C.name, C.kw = env, kw; C.tod = TOD.get(tod, tod); random.seed(17)
    if C.tod not in SKY: C.tod = "day"
    ins = SETS[env]["inside"]
    if ins:   # what is outside the windows
        w = bpy.context.scene.world; bg = next(n for n in kit.nodes(w).nodes if n.type == "BACKGROUND"); c, s = dict(day=((.62, .75, .92), 1.6), morning=((.95, .82, .62), 1.5), evening=((1, .55, .28), .9), dusk=((.25, .3, .5), .35), night=((.012, .02, .05), .5), dawn=((.9, .6, .5), .7), overcast=((.7, .74, .8), 1.2), moonrise=((.03, .04, .08), .6))[C.tod]; bg.inputs[0].default_value = (*c, 1); bg.inputs[1].default_value = s
    globals()[env]()
