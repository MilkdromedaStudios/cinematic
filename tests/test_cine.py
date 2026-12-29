"""python -m unittest discover tests   (CINE_SMOKE=1 also renders a small film)"""
import os, pathlib, subprocess, sys, tempfile, time, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from cine import assets, audio, ff, fountain, lang, plan, sets
HEAD = "cast a = girl\ncast b = boy\nscene kitchen\nset a .5,0 face=b\nset b -.5,0 face=a\n"
P = lambda t: plan.plan(HEAD+t, tts=False)

class Language(unittest.TestCase):
    def test_comments_colours_and_inline(self):
        s = lang.parse('cast a = girl topcolor=#ff0000 # red\nshot ms a ;; wait 2'); self.assertEqual(s[0]["kw"]["topcolor"], "#ff0000"); self.assertEqual([x["op"] for x in s], ["cast", "shot", "wait"])
    def test_dialogue(self):
        s = lang.parse("a (sad, whisper): Wait: what? [vo]")[0]; self.assertEqual((s["op"], s["args"][1], s["tags"]), ("say", "Wait: what?", ["sad", "whisper", "vo"]))
    def test_macro(self): self.assertEqual(lang.parse("define m\nshot ms $who\nend\nuse m who=a")[0]["args"], ["ms", "a"])
    def test_quotes(self): self.assertEqual(lang.parse('title "Two; words # here"')[0]["args"], ["Two; words # here"])
    def test_errors_name_the_line(self):
        for code, word in (("shot ms zed", "zed"), ("shot ms a\na flyy", "flyy"), ("shot ms a\na (sad: hi", "understand"), ("shot blah a", "size"), ('title "x', "quote"), ("scene mars", "mars"), ("prop q nonsense", "nonsense"), ("shot ms a\nfx nope", "nope"), ("shot ms a\na take stone", "stone"), ("zed: hi", "cast")):
            with self.assertRaises(lang.SceneError, msg=code) as e: P(code)
            self.assertIn(word, str(e.exception)); self.assertIn("line", str(e.exception))

    def test_unknown_colours_are_caught_before_rendering(self):
        for code in ("prop p poster color=blurple\nshot ms a", "cast c = girl topcolor=blurple", "light rimcolor=blurple"):
            with self.assertRaises(lang.SceneError) as e: P(code)
            self.assertIn("blurple", str(e.exception))

class Import(unittest.TestCase):
    def test_screenplay_becomes_a_film_and_hand_made_scenes_survive(self):
        with tempfile.TemporaryDirectory() as d:
            fountain.main(str(ROOT/"examples"/"lemonade.fountain"), d); f = sorted((pathlib.Path(d)/"scenes").glob("*.cine")); self.assertEqual(len(f), 2)
            self.assertIn("cast sam = boy age=12", (pathlib.Path(d)/"cast.cine").read_text(encoding="utf-8")); self.assertIn("On one lemon?", f[0].read_text(encoding="utf-8")); p = plan.plan((pathlib.Path(d)/"movie.cine").read_text(encoding="utf-8"), base=d, tts=False); self.assertGreaterEqual(len(p.shots), 4)
            f[1].write_text("# hand-made\n"+f[1].read_text(encoding="utf-8"), encoding="utf-8"); keep = f[1].read_text(encoding="utf-8"); fountain.main(str(ROOT/"examples"/"lemonade.fountain"), d); self.assertEqual(f[1].read_text(encoding="utf-8"), keep)

class Planning(unittest.TestCase):
    def test_dialogue_sets_length(self):
        s = P("shot ms a\na: One two three four five six seven eight.\nshot cu b\nb: Yes.").shots; self.assertGreater(s[0]["spec"]["dur"], s[1]["spec"]["dur"]); self.assertEqual(s[0]["spec"]["n"], round(s[0]["spec"]["dur"]*24))
    def test_positions_carry_over(self): s = P("shot ms a\na walk 2,-1\nshot ms a\nwait 1").shots; self.assertAlmostEqual(s[1]["spec"]["actors"]["a"]["start"]["pos"][0], 2)
    def test_parallel_and_blocking(self):
        a = P("shot ms a\na walk 2,-1\nb nod").shots[0]["spec"]["actors"]; b = P("shot ms a\na walk 2,-1 !\nb nod").shots[0]["spec"]["actors"]; self.assertEqual(a["b"]["acts"][0]["t0"], .25); self.assertGreater(b["b"]["acts"][0]["t0"], 1)
    def test_face_someone_placed_later(self): s = plan.plan("cast a = girl\ncast b = boy\nscene kitchen\nset a 0,0 face=b\nset b 1,0\nshot two a b\nwait 1", tts=False).shots; self.assertAlmostEqual(s[0]["spec"]["actors"]["a"]["start"]["yaw"], 90)
    def test_a_held_touch_starts_before_the_shot(self): s = P("prop q mug at=table\nshot ms a\na reach q held=yes").shots[0]["spec"]["actors"]["a"]["acts"]; self.assertLess(next(x for x in s if x.get("name") == "reach")["t0"], 0)
    def test_every_verb(self):
        args = dict(walk="1,1", give="q to b", put="q table", throw="q 1,1", highfive="b", fistbump="b", handshake="b", hug="b", push="b", shove="b", face="b", turn="left", reach="b", touch="b", grab="q", use="q", take="q", pick="up q", hold="q", catch="q", place="q table", drop="q", feel="sad", run="1,1", sprint="1,1", sneak="1,1", march="1,1", jog="1,1", stroll="1,1")
        for v in sorted(plan.ALLV): P(f"prop q mug at=table\nshot ms a\na {v} {args.get(v, '')}")
    def test_every_set_plans_and_lists_assets(self):
        for e in sets.SETS: s = plan.plan(f"cast a = man\nscene {e} night\nshot wide a\na: Hi.", tts=False).shots; assets.needs([x["spec"] for x in s])
    def test_every_fx(self):
        for f in plan.FXK: P(f"shot ms a\nfx {f} at=0,0")
    def test_examples(self):
        for f in (ROOT/"examples").rglob("*.cine"): plan.plan(f.read_text(encoding="utf-8"), f.name, str(f.parent), tts=False)

class Sound(unittest.TestCase):
    def test_effects_are_finite(self):
        import numpy as np
        for k, f in audio.SFX.items(): x = f(None); self.assertTrue(np.isfinite(x).all() and 0 < abs(x).max() <= 1, k)
    def test_mix_length(self):
        import wave; s = P("shot ms a\nsfx bell\nwait 1.5").shots
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.wav"); audio.mix(s, p)
            with wave.open(p) as w: self.assertAlmostEqual(w.getnframes()/w.getframerate(), s[0]["spec"]["dur"], places=2)

class Motion(unittest.TestCase):
    def test_lips_always_close_for_p_b_m_and_f_v(self):
        sys.path.insert(0, str(ROOT/"cine"/"blender")); import lips
        vis = [(.05+.07*i, v, .8, .07) for i, v in enumerate((21, 2, 18, 1, 21, 9, 21, 7, 18, 11, 21, 8, 14, 21))]; T = lips.track(vis, [.2]*60, 1.0)
        for t, v, _, _ in vis:
            if v in (18, 21): self.assertGreater(max(lips.at(T, k/24)[2] for k in range(int(t*24)-1, int(t*24)+2)), .85, (t, v))      # even at 24 frames a second and very fast speech
        self.assertGreater(lips.at(T, vis[1][0]-lips.LEAD)[1], .2); self.assertEqual(lips.at(T, 9)[1], 0); self.assertLess(T["shapes"].max(), 1.3)
    def test_options(self):
        self.assertEqual(plan.plan("cast a = girl freckles=.5\nscene street night wet=yes\nset a 0,0 idle=0\nshot ms a\nwait 1", tts=False).shots[0]["spec"]["actors"]["a"]["start"]["idle"], 0); self.assertEqual(P("prop q ball 1,2,.5\nshot ms a\nwait 1").shots[0]["spec"]["props"]["q"]["start"]["pos"][:2], [1, 2])
        with self.assertRaises(lang.SceneError): P("scene street wet=maybe")
    def test_thrown_things_fly_and_knock_others_over(self):
        code = """import sys; sys.path[:0] = [r'%s', r'%s']
import kit, fx, tempfile, os
sc = kit.fresh(); f = kit.box('floor', (20, 20, .2), (0, 0, -.1), kit.mat('f'), bev=0); a, b, c = (kit.empty(n, p) for n, p in (('a', (-1.5, 0, .3)), ('b', (0, 0, 0)), ('c', (0, 3, 0))))
for r, s in ((a, .2), (b, .3), (c, .3)): kit.box(r.name+'x', (s, s, s), (0, 0, s/2), kit.mat('m'), r, bev=0)
r = fx.simulate(sc, [('a', a, .2, (6, 0, 1)), ('b', b, .2, None), ('c', c, .2, None)], [f], [], 1.5, 24, os.path.join(tempfile.mkdtemp(), 'p.npz')); print('MOVED', *(round(float(abs(r[k][:, 0]-r[k][0, 0]).max()), 2) for k in 'abc'))""" % (ROOT/"cine"/"blender", ROOT)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        if "No module named 'bpy'" in r.stderr: self.skipTest("needs Blender")
        self.assertIn("MOVED", r.stdout, r.stderr[-800:]); a, b, c = map(float, r.stdout.split("MOVED")[1].split()[:3]); self.assertGreater(a, .9); self.assertGreater(b, .1); self.assertLess(c, .01)

@unittest.skipUnless(os.environ.get("CINE_SMOKE"), "set CINE_SMOKE=1 to render")
class Render(unittest.TestCase):
    def cine(self, *a, **k): return subprocess.run([sys.executable, "-m", "cine", *map(str, a)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, env=dict(os.environ, PYTHONUTF8="1"), **k)
    def test_film_resume_and_paste(self):
        out = ROOT/"out"/"smoke.mp4"; out.unlink(missing_ok=True); r = self.cine("render", "tests/smoke.cine", "-o", out, "--fresh", "--workers", 2); print(r.stdout[-1500:], r.stderr[-3000:]); self.assertEqual(r.returncode, 0)
        i = ff.run(["-i", out, "-f", "null", "-"]); self.assertEqual(i.returncode, 0); self.assertGreater(out.stat().st_size, 8000); self.assertIn("Hello Bob", out.with_suffix(".srt").read_text(encoding="utf-8")); t = time.time()
        r = self.cine("render", "tests/smoke.cine", "-o", out); self.assertIn("0 frames to render", r.stdout); print("second run", round(time.time()-t, 1), "s")
        code = (ROOT/"tests"/"smoke.cine").read_text(encoding="utf-8").replace("Oh!", "Oh, no!")+"go\n"; r = self.cine("render", "-o", out, input=code); print(r.stdout[-700:], r.stderr[-1500:]); self.assertEqual(r.returncode, 0); self.assertIn("1 already done", r.stdout)
if __name__ == "__main__": unittest.main()
