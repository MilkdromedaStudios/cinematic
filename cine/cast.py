"""Cast presets: who a 'girl', 'boy', 'man' ... is before the scene code customises them."""
KINDS = {
    "girl": dict(gender=.08, age=11, height=.5, hair="braids", top="tshirt", bottom="jeans", shoes="sneakers", voice="af_bella", pitch=1.13), "boy": dict(gender=.92, age=11, height=.5, hair="messy", top="tshirt", bottom="cargo", shoes="trainers", voice="am_puck", pitch=1.24),
    "teen_girl": dict(gender=.05, age=16, hair="long", outfit="girl_tee_jeans", shoes="sneakers", voice="af_nova", pitch=1.04), "teen_boy": dict(gender=.95, age=16, hair="short", outfit="tee_jeans", shoes="trainers", voice="am_echo", pitch=1.04),
    "woman": dict(gender=.03, age=36, hair="bob", outfit="blouse_skirt", shoes="black", voice="af_heart", pitch=1.0), "man": dict(gender=.97, age=40, hair="neat", outfit="denim", shoes="brown", voice="am_michael", pitch=1.0),
    "oldwoman": dict(gender=.05, age=70, hair="bob2", haircolor="#a8a39a", top="sweater", bottom="slacks", topcolor="maroon", bottomcolor="charcoal", shoes="loafers", voice="bf_emma", pitch=.94), "oldman": dict(gender=.96, age=70, hair="swept", top="sweater", bottom="slacks", topcolor="olive", bottomcolor="charcoal", shoes="brown", voice="bm_george", pitch=.95),
}
KINDS["kid"] = KINDS["boy"]
REC = ("gender", "age", "height", "weight", "muscle", "proportions", "race", "skin", "hair", "haircolor", "browcolor", "brows", "eyes", "outfit", "top", "bottom", "topcolor", "bottomcolor", "trim", "pattern", "patterncolor", "shoes", "shoecolor", "glasses", "glassescolor", "hat", "hatcolor", "shape", "freckles", "stubble", "blush")
NUM = ("gender", "age", "height", "weight", "muscle", "proportions", "brows", "freckles", "stubble", "blush")
CROWD = [("girl", dict(topcolor="crimson", hair="ponytail", haircolor="lightbrown", skin="fair")), ("boy", dict(topcolor="orange", bottomcolor="denim", hair="afro", skin="dark", race="african")), ("woman", dict(outfit="girl_tee_jeans", topcolor="teal", hair="bun", skin="tan", age=41)), ("man", dict(outfit="jacket_jeans", hair="short", skin="brown", race="indian")),
         ("boy", dict(top="polo", topcolor="sky", bottomcolor="navy", bottom="slacks", hair="side", skin="asian", race="asian", haircolor="black")), ("girl", dict(topcolor="lavender", bottomcolor="charcoal", hair="bangs", skin="light", haircolor="darkbrown")), ("woman", dict(top="sweater", topcolor="mint", bottom="slacks", bottomcolor="charcoal", skin="dark", race="african", hair="curls", haircolor="black", age=45)), ("man", dict(outfit="stripes_jeans", hair="crew", skin="fair", age=52))]

def recipe(kind, kw):
    if kind not in KINDS: raise KeyError(f"unknown cast kind '{kind}' (use {', '.join(KINDS)})")
    b = dict(KINDS[kind]); o = dict(kw)
    if "outfit" in o: b.pop("top", 0); b.pop("bottom", 0)
    elif "top" in o or "bottom" in o: b.pop("outfit", 0); b.setdefault("top", "tshirt"); b.setdefault("bottom", "slacks")
    b.update(o); r = {k: (float(b[k]) if k in NUM else b[k]) for k in REC if k in b and b[k] not in (None, "", "none", "no") or k == "hair" and k in b}
    v = dict(voice=b.get("voice"), pitch=float(b.get("pitch", 1)), speed=float(b.get("speed", 1)), fx=b.get("fx")); return r, v
