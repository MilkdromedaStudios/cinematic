"""Props: Poly Haven models by short name, procedural builders for everything else. Origin = centre of the base."""
import math, os, random
import bpy
from mathutils import Vector
from kit import *
PH = dict(clock="mantel_clock_01", alarm="alarm_clock_01", wallclock="wall_clock", grandfather="vintage_grandfather_clock_01", watch="vintage_pocket_watch", desklamp="desk_lamp_arm_01", chair="dining_chair_02", schoolchair="SchoolChair_01", schooldesk="SchoolDesk_01",
          stool="metal_stool_01", woodstool="wooden_stool_01", desk="metal_office_desk", table="wooden_table_02", sofa="Sofa_01", box="cardboard_box_01", crate="wooden_crate_02", toolbox="metal_toolbox", screwdriver="screwdriver", pliers="pliers", magnifier="magnifying_glass_01",
          vise="bench_vice_01", drill="drill_press_01", binder="binder_notebook", clipboard="clipboard", notepad="office_notepads", laptop="classic_laptop", mug="pot_enamel_01", teaset="tea_set_01", microwave="vintage_microwave", stove="electric_stove", radio="vintage_radio_transceiver", boombox="boombox",
          cassette="portable_cassette_player", tapedeck="cassette_player", oillamp="vintage_oil_lamp", flashlight="vintage_flashlight", megaphone="Megaphone_01", plant="potted_plant_04", fern="fern_02", rock="rock_09", boulder="boulder_01", log="dead_tree_trunk_02", stump="tree_stump_01", bench="painted_wooden_bench",
          trash="metal_trash_can", trashbag="trashbag", ladder="wooden_ladder", wetfloor="WetFloorSign_01", firealarm="fire_alarm", glasses="round_spectacles", photo="standing_picture_frame_01", register="CashRegister_01", tv="television_02", suitcase="vintage_suitcase", ball="football", bat="baseball_bat", apple="food_apple_01",
          circuit="circuit_board", multimeter="retro_multimeter", chemistry="chemistry_set", microscope="vintage_microscope", burner="bunsen_burner", tape="measuring_tape_01", stapler="vintage_stapler", car="covered_car", shelf="steel_frame_shelves_01", bookshelf="wooden_bookshelf_worn", nightstand="painted_wooden_nightstand", crate_plastic="plastic_crate_01", streetlamp="street_lamp_01")
AXIS_Z = {"screwdriver", "pliers"}

def volcano(p, k):
    s = float(k.get("size", .62)); m = mat("papermache", (.20, .115, .07), .95, bump=.9, bscale=14, noise=.35); lava = mat("lava", (.55, .06, .01), .3, coat=.6, emit=float(k.get("glow", .25))); rng = random.Random(4); V, F = [], []; n, r = 40, 14
    for i in range(r):
        z = i/(r-1); R0 = (.50*(1-z)**1.55+.085)*s*1.25
        for j in range(n): a = 2*math.pi*j/n; w = 1+.13*math.sin(a*5+z*3)*(1-z)+rng.uniform(-.045, .045); V.append((R0*w*math.cos(a), R0*w*math.sin(a), z*s*.72+rng.uniform(-.006, .006)))
    for i in range(r-1): F += [(i*n+j, i*n+(j+1) % n, (i+1)*n+(j+1) % n, (i+1)*n+j) for j in range(n)]
    mesh("cone", V, F, m, p, True); torus("rim", .10*s, .02*s, (0, 0, .72*s), m, p); cyl("pool", .095*s, .02, (0, 0, .70*s), lava, p)
    for j in range(7):
        a = j*.9+.2; L = rng.uniform(.35, .8); pts = []
        for q in range(7): z = 1-L*q/6; rr = (.50*(1-z)**1.55+.085)*s*1.25*1.02+.004; b = a+.12*math.sin(q*1.7+j); pts.append((rr*math.cos(b), rr*math.sin(b), z*s*.72))
        tube("flow", pts, .017*s*rng.uniform(.8, 1.4), lava, p)
    box("base", (1.36*s, 1.36*s, .02), (0, 0, .0), surf("plywood", 1, (.5, .36, .2)), p)
def seismograph(p, k):
    w = surf("oak_wood_planks", .9, (.5, .33, .18)); br = mat("brass", "brass", .3, 1); box("base", (.46, .24, .025), (0, 0, .0125), w, p); d = cyl("drum", .065, .17, (.10, 0, .115), mat("paper", (.85, .82, .74), .8), p, axis="Y"); d["spin"] = 1.0
    for y in (-.092, .092): cyl("cap", .068, .008, (.10, y, .115), br, p, axis="Y"); box("post", (.02, .008, .12), (.10, y*1.12, .07), w, p)
    for i in range(9): tube("trace", [(.10+.0655*math.sin(a/14*6.283), -.07+i*.017+.003*math.sin(a*2.2), .115+.0655*math.cos(a/14*6.283)) for a in range(15)], .0006, mat("ink", (.03, .03, .1), .5), d and p, smooth=False)
    box("post2", (.022, .022, .24), (-.17, 0, .14), w, p); arm = empty("arm", (-.17, 0, .19), p); arm["wiggle"] = float(k.get("wiggle", .15)); box("pen", (.30, .007, .007), (.14, 0, 0), mat("pen", (.55, .4, .22), .5), arm); cyl("nib", .003, .03, (.275, 0, -.012), br, arm); ball("weight", .022, (.03, 0, -.02), br, arm)
def trifold(p, k):
    c = k.get("color", "white"); m = mat("board"+c, c, .85); acc = mat("bacc"+str(k.get("accent", "blue")), k.get("accent", "blue"), .8); ink = mat("ink2", (.03, .03, .05), .8); W, H = .6, .9
    for sx, a in ((0, 0), (-1, 32), (1, -32)):
        q = empty("panel", (sx*W/2, 0, 0), p); q.rotation_euler.z = R(a); w = W if sx == 0 else W/2; cx = sx*w/2; box("card", (w, .006, H), (cx, 0, H/2), m, q, 0); rng = random.Random(int(sx+3+len(k.get("title", ""))))
        if sx == 0: box("tb", (w*.92, .004, .15), (0, -.005, H*.87), acc, q, 0); text(k.get("title", "SCIENCE!"), min(.085, 1.0/max(6, len(k.get("title", "SCIENCE!")))), (0, -.009, H*.87), mat("btx", (.95, .94, .9), .8), parent=q)
        for z in (.62, .36, .12):
            if sx and z == .62: box("tb2", (w*.8, .004, .06), (cx, -.005, H*.88), acc, q, 0)
            cw = w*rng.uniform(.38, .5); box("photo", (cw, .003, .15), (cx-w*.2, -.005, z*H+.05), mat(f"ph{rng.randint(0, 5)}", (rng.uniform(.1, .5), rng.uniform(.15, .45), rng.uniform(.1, .5)), .6, noise=.5, bscale=9), q, 0)
            for i in range(5): box("line", (w*rng.uniform(.24, .36), .002, .008), (cx+w*.24, -.005, z*H+.1-i*.026), ink, q, 0)
def device(p, k):
    """the artefact: a palm-sized brass-and-glass sphere with nested rings, a dark core and one missing piece"""
    r = float(k.get("size", .075)); g = float(k.get("glow", 0)); br = mat("dbrass", (.42, .27, .10), .28, 1, bump=.15, bscale=120); st = mat("dsteel", (.32, .33, .36), .3, 1); c = k.get("color", "#ffb35a"); core = bpy.data.materials.new("core"); b = bsdf(core); b.inputs["Base Color"].default_value = (.02, .02, .03, 1); b.inputs["Emission Color"].default_value = (*rgb(c), 1); b.inputs["Emission Strength"].default_value = g; core["glow"] = 1; p["glow"] = g
    e = empty("spin", (0, 0, r), p); ball("core", r*.60, (0, 0, 0), core, e); 
    for i, (rot, rr) in enumerate((((0, 0, 0), .97), ((90, 0, 0), .90), ((90, 90, 0), .83), ((45, 20, 0), .76))): t = torus("ring", r*rr, r*.055, (0, 0, 0), br if i % 2 == 0 else st, e, rot); t["ring"] = i+1
    for i in range(12): a = i*math.pi/6; cyl("stud", r*.045, r*.16, (r*.97*math.cos(a), r*.97*math.sin(a), 0), st, e, seg=12, bev=0)
    for i in range(3): a = i*2.094+.4; tube("rib", [(r*.95*math.sin(q)*math.cos(a), r*.95*math.sin(q)*math.sin(a), r*.95*math.cos(q)) for q in (0.0, .5, 1.0, 1.5, 2.1, 2.7, 3.14)], r*.03, br, e)
    l = light("POINT", (0, 0, 0), 1.2*g, rgb(c), r*.5, parent=e, name="devlight"); l["glowlight"] = 1.2
def meteor(p, k):
    s = float(k.get("size", .5)); rng = random.Random(2); from mathutils import noise; m = mat("scorched", (.03, .026, .024), .75, bump=1, bscale=18, noise=.4); o = ball("rock", s/2, (0, 0, s*.33), m, p, 40)
    for v in o.data.vertices: v.co *= 1+.32*noise.noise(v.co*5/s)+.10*noise.noise(v.co*14/s)
    if k.get("open"):
        for v in o.data.vertices:
            if v.co.z > s*.18: v.co.z = s*.18-(.10*s if v.co.xy.length < s*.22 else 0)
    if float(k.get("glow", 0)): light("POINT", (0, 0, s*.8), 8*float(k["glow"]), k.get("color", "#ff9040"), .15, parent=p)
def ribbon(p, k):
    m = mat("satin"+k.get("color", "blue"), k.get("color", "blue"), .35, sheen=.5); cyl("disc", .035, .008, (0, 0, .11), m, p, axis="Y"); torus("ruffle", .04, .009, (0, 0, .11), m, p, (90, 0, 0)); cyl("medal", .024, .01, (0, -.004, .11), mat("cream", "cream", .6), p, axis="Y"); text(k.get("text", "1st"), .02, (0, -.0105, .11), m, parent=p)
    for x, a in ((-.013, 7), (.013, -7)): box("tail", (.022, .002, .10), (x, 0, .045), m, p, 0, (0, a, 0))
def cup(p, k): cyl("cup", .030, .095, (0, 0, .0475), mat("cup"+k.get("color", "white"), k.get("color", "white"), .7), p, r2=.041); cyl("drink", .037, .002, (0, 0, .088), mat("tea", (.12, .05, .02), .1), p, bev=0)
def backpack(p, k):
    m = mat("pack"+k.get("color", "navy"), k.get("color", "navy"), .85, bump=.3, bscale=300); o = box("bag", (.30, .15, .42), (0, 0, .21), m, p, .06); o.modifiers["b"].segments = 5; q = box("pocket", (.24, .07, .20), (0, -.10, .13), m, p, .03); q.modifiers["b"].segments = 4
    for x in (-.08, .08): tube("strap", [(x, .07, .38), (x*1.1, .15, .30), (x*1.2, .15, .14), (x, .07, .05)], .012, m, p)
    tube("handle", [(-.03, 0, .42), (0, 0, .46), (.03, 0, .42)], .007, m, p)
def bike(p, k):
    fr = mat("bike"+k.get("color", "crimson"), k.get("color", "crimson"), .3, .2, coat=.8); bk = mat("rubber", (.02, .02, .02), .8); st = mat("chrome", "silver", .2, 1); r = .28; e = empty("b", (0, 0, 0), p)
    for x in (-.46, .46):
        w = empty("wheel", (x, 0, r), e); w["wheel"] = r; torus("tyre", r-.02, .02, (0, 0, 0), bk, w, (90, 0, 0)); torus("rimm", r-.045, .008, (0, 0, 0), st, w, (90, 0, 0)); cyl("hub", .018, .07, (0, 0, 0), st, w, axis="Y")
        for i in range(12): a = i*math.pi/6; tube("spoke", [(0, .02*(-1)**i, 0), ((r-.045)*math.cos(a), 0, (r-.045)*math.sin(a))], .0012, st, w, smooth=False)
    A, B, C, D = (-.46, 0, r), (-.10, 0, .26), (-.20, 0, .62), (.34, 0, .66)
    for a, b in ((A, B), (A, C), (B, C), (B, D), (C, D)): tube("f", [a, b], .015, fr, e, smooth=False)
    tube("fork", [(.32, 0, .74), (.36, 0, .56), (.46, 0, r)], .013, st, e); tube("bar", [(.26, -.26, .80), (.33, -.12, .80), (.32, 0, .75), (.33, .12, .80), (.26, .26, .80)], .011, st, e); box("seat", (.24, .13, .05), (-.23, 0, .71), bk, e, .02); tube("post", [(-.20, 0, .60), (-.23, 0, .69)], .012, st, e); cyl("crank", .07, .01, (-.10, -.03, .26), st, e, axis="Y")
def poster(p, k): w, h = float(k.get("w", .5)), float(k.get("h", .7)); box("sheet", (w, .003, h), (0, 0, 0), mat("sheet"+k.get("color", "cream"), k.get("color", "cream"), .8), p, 0); text(k.get("text", "?").replace("|", "\n"), float(k.get("size", .07)), (0, -.004, 0), mat("ptx"+k.get("ink", "navy"), k.get("ink", "navy"), .8), parent=p)
def banner(p, k): w = float(k.get("w", 5)); h = float(k.get("h", .7)); box("cloth", (w, .01, h), (0, 0, 0), mat("ban"+k.get("color", "navy"), k.get("color", "navy"), .85), p, 0); text(k.get("text", "BANNER"), float(k.get("size", .32)), (0, -.012, 0), mat("bant", k.get("ink", "gold"), .7), parent=p)
def flyer(p, k): box("paper", (.216, .279, .001), (0, 0, .001), mat("fly"+k.get("color", "yellow"), k.get("color", "yellow"), .85), p, 0); text(k.get("text", "SCIENCE|FAIR|TONIGHT").replace("|", "\n"), .04, (0, 0, .003), mat("flyt", (.03, .03, .05), .9), (0, 0, 0), p, extrude=.0002)
def whiteboard(p, k): box("wb", (2.4, .02, 1.2), (0, 0, 0), mat("wbm", (.88, .89, .9), .15, coat=.4), p); [box("wf", s, l, mat("alu", "silver", .3, 1), p) for s, l in (((2.46, .04, .03), (0, 0, .615)), ((2.46, .04, .03), (0, 0, -.615)), ((.03, .04, 1.26), (1.215, 0, 0)), ((.03, .04, 1.26), (-1.215, 0, 0)), ((1.8, .08, .015), (0, -.05, -.62)))]; text(k.get("text", "").replace("|", "\n"), float(k.get("size", .13)), (0, -.013, 0), mat("mk"+k.get("ink", "blue"), k.get("ink", "blue"), .7), parent=p, extrude=.0002)
def lever(p, k): br = mat("brass", "brass", .28, 1); box("lb", (.12, .09, .03), (0, 0, .015), mat("ebony", (.03, .02, .015), .4), p); cyl("pivot", .02, .07, (0, 0, .045), br, p, axis="Y"); a = empty("larm", (0, 0, .045), p); a["lever"] = 1; cyl("stick", .006, .16, (0, 0, .08), br, a); ball("knob", .018, (0, 0, .165), mat("knob", (.25, .02, .02), .25, coat=.8), a)
def chamois(p, k):
    m = mat("chamois", (.55, .38, .18), .95, sheen=.4, bump=.3, bscale=80); n = 24; r = float(k.get("size", .085)); V, F = [], []
    for i in range(n+1):
        for j in range(n+1): x, y = (i/n-.5)*.34, (j/n-.5)*.34; d = math.hypot(x, y); z = math.sqrt(max(0, (r*1.05)**2-d*d))+r if d < r*1.05 else max(.003, r-(d-r)*3.4)+.004*math.sin(math.atan2(y, x)*7)*min(1, (d-r)*20); V.append((x, y, z))
    for i in range(n):
        for j in range(n): a = i*(n+1)+j; F.append((a, a+n+1, a+n+2, a+1))
    o = mesh("cloth", V, F, m, p, True); s = o.modifiers.new("s", "SUBSURF"); s.levels = s.render_levels = 1
def paper(p, k): o = box("paper", (.21, .28, .002), (0, 0, .001), mat("paperw", (.86, .84, .78), .85), p, 0); [box("ln", (.16*random.Random(i).uniform(.6, 1), .003, .0006), (-.01, .10-i*.022, .0024), mat("ink", (.03, .03, .1), .5), p, 0) for i in range(9)]
def notebook(p, k): c = k.get("color", "teal"); box("cover", (.15, .21, .016), (0, 0, .008), mat("nb"+c, c, .6), p, .003); box("pages", (.142, .204, .012), (.005, 0, .008), mat("paperw", (.86, .84, .78), .85), p, 0); text(k.get("text", "NOTES"), .022, (0, .05, .0165), mat("nbt", (.9, .88, .8), .7), (0, 0, 0), p, extrude=.0002)
def candle(p, k): cyl("wax", .022, .09, (0, 0, .045), mat("wax", (.8, .72, .55), .5), p); ball("flame", .012, (0, 0, .11), mat("flame", (1, .45, .08), .5, emit=30), p, 12, (1, 1, 2)); light("POINT", (0, 0, .14), 6, "#ff9440", .02, parent=p)
def tableprop(p, k):
    w, d, h = float(k.get("w", 1.8)), float(k.get("d", .75)), float(k.get("h", .74)); m = mat("tcloth"+k["cloth"], k["cloth"], .9, bump=.2, bscale=300) if k.get("cloth") else mat("folding", (.62, .60, .55), .55, noise=.05); box("top", (w, d, .03), (0, 0, h-.015), m, p); st = mat("legs", (.25, .25, .27), .4, .9)
    if k.get("cloth"): box("skirt", (w+.01, .012, h-.12), (0, -d/2, (h+.09)/2), m, p, 0)
    for x in (-w*.42, w*.42): tube("leg", [(x, -d*.4, h-.03), (x, -d*.4, 0.02), (x, d*.4, .02), (x, d*.4, h-.03)], .013, st, p, smooth=False)
def ruler(p, k): box("r", (.30, .03, .003), (0, 0, .002), mat("rul", "yellow", .5), p, 0)
def pencil(p, k): cyl("pc", .0038, .17, (0, 0, .004), mat("pcl", "#d9a114", .4), p, seg=6, axis="X"); cyl("tip", .0036, .012, (.091, 0, .004), mat("pct", (.03, .03, .03), .5), p, r2=.0004, seg=8, axis="X", bev=0)
def phone(p, k): box("body", (.072, .008, .148), (0, 0, .074), mat("glass", (.01, .01, .012), .08, coat=1), p, .003); s = box("scr", (.064, .001, .136), (0, -.0046, .074), mat("screen", (.35, .55, .9), .2, emit=1.5), p, 0)
def cube(p, k): box("cube", [float(x) for x in str(k.get("size", ".3")).split("x")]*(1 if "x" in str(k.get("size", "")) else 3), (0, 0, float(str(k.get("size", ".3")).split("x")[-1])/2), mat("cube"+k.get("color", "grey"), k.get("color", "grey"), float(k.get("rough", .5)), float(k.get("metal", 0))), p)
def sphere(p, k): r = float(k.get("size", .3))/2; ball("sph", r, (0, 0, r), mat("sph"+k.get("color", "grey"), k.get("color", "grey"), float(k.get("rough", .4)), float(k.get("metal", 0)), emit=float(k.get("glow", 0))), p)
def timeclock(p, k):
    """a round wall clock set to a time of your choice: time=11:51 or time=11:51:40"""
    r = float(k.get("size", .32))/2; v = [float(x) for x in str(k.get("time", "10:10")).split(":")]+[0, 0]; hr, mi, se = v[0], v[1], v[2]; ink = mat("tcink", (.015, .015, .018), .5); red = mat("tcred", (.55, .03, .02), .4)
    cyl("face", r*.95, .02, (0, 0, 0), mat("tcface", (.86, .85, .80), .5), p, axis="Y", bev=0, seg=64); torus("rim", r*.97, r*.055, (0, -.008, 0), mat("tcrim", (.05, .05, .055), .35, coat=.4), p, (90, 0, 0), 64)
    def bar(L, w, a, y, m, back=0): e = empty("h", (0, y, 0), p); e.rotation_euler.y = R(a); box("bar", (w, .002, L+back), (0, 0, (L-back)/2), m, e, 0)
    for i in range(60): a = R(i*6); q = i % 5 == 0; L = r*(.09 if q else .04); e = empty("t", (math.sin(a)*(r*.86-L/2), -.0105, math.cos(a)*(r*.86-L/2)), p); e.rotation_euler.y = a; box("tick", (r*(.022 if q else .009), .001, L), (0, 0, 0), ink, e, 0)
    for i in range(1, 13): a = R(i*30); text(str(i), r*.20, (math.sin(a)*r*.64, -.011, math.cos(a)*r*.64-r*.065), ink, parent=p)
    mi += se/60; hr += mi/60; bar(r*.45, r*.055, hr*30, -.013, ink, r*.08); bar(r*.68, r*.04, mi*6, -.016, ink, r*.08); bar(r*.74, r*.013, se*6, -.019, red, r*.16); cyl("hub", r*.045, .014, (0, -.015, 0), red, p, axis="Y", bev=0)
def lamp(p, k): r = model("desk_lamp_arm_01", parent=p, size=.55); light("SPOT", (0, -.12, .5), float(k.get("power", 30)), "#ffc27a", .05, (0, -.3, 0), p, 110)
def portal(p, k):
    c = k.get("color", "#8fd0ff"); torus("ring", 1.1, .02, (0, 0, 1.2), mat("pring", c, .5, emit=20), p, (90, 0, 0)); o = cyl("disc", 1.08, .01, (0, 0, 1.2), mat("pdisc", c, .5, emit=2.5, noise=.6, bscale=2), p, axis="Y", bev=0); light("AREA", (0, -.1, 1.2), 200, c, 1.6, (0, -3, 1), p)
BUILD = {n: f for n, f in list(globals().items()) if callable(f) and getattr(f, "__module__", "") == __name__ and f.__code__.co_varnames[:2] == ("p", "k")}
BUILD["foldingtable"] = tableprop
ALIAS = dict(stone="rock", journal="notebook", book="notebook", foldtable="foldingtable", bag="backpack", bicycle="bike", sign="poster", cloth="chamois")

def build(kind, kw, name):
    """-> root empty holding the prop. kind: builder name, short model name, `ph:<any Poly Haven id>` or `file:<path.glb|.blend|.obj>`"""
    root = empty(name); kind = ALIAS.get(kind, kind); k = {a: b for a, b in kw.items()}
    if kind in BUILD: BUILD[kind](root, k)
    elif kind.startswith("file:"): _file(root, kind[5:])
    else:
        a = kind[3:] if kind.startswith("ph:") else PH.get(kind)
        if a is None: raise ValueError(f"unknown prop '{kind}'")
        if not model(a, parent=root, size=float(k["size"]) if k.get("size") and kind not in BUILD else None, pick=k.get("pick")): box("missing", (.2, .2, .2), (0, 0, .1), mat("missing", "grey"), root)
    if kw.get("scale"): root["pscale"] = float(kw["scale"])
    return root
def _file(root, p):
    before = set(bpy.data.objects); e = p.lower().rsplit(".", 1)[-1]
    if e in ("glb", "gltf"): bpy.ops.import_scene.gltf(filepath=p)
    elif e == "obj": bpy.ops.wm.obj_import(filepath=p)
    elif e == "fbx": bpy.ops.import_scene.fbx(filepath=p)
    elif e == "blend":
        with bpy.data.libraries.load(p) as (s, t): t.objects = list(s.objects)
        for o in t.objects: o and bpy.context.scene.collection.objects.link(o)
    else: raise ValueError(f"cannot import '{p}'")
    for o in set(bpy.data.objects)-before:
        if o.type in ("CAMERA", "LIGHT") and e != "blend": bpy.data.objects.remove(o)
        elif o.parent is None: o.parent = root
