"""Lip sync: turns timed phonemes into mouth motion the way speech works. Neighbouring sounds blend, lips get ready early for round
vowels, and they always really close for p, b and m and touch the teeth for f and v, however fast the line is."""
import numpy as np
HZ = 100; LEAD = .035        # the mouth moves a moment before the sound is heard
#            hold  early late   (seconds): how strongly a sound insists on its shape and how far it spreads
VOWEL, CONS, ROUND = (1.35, .075, .085), (.45, .045, .050), (1.4, .13, .09)
KIND = {**{v: VOWEL for v in (1, 2, 4, 5, 6, 9, 10, 11)}, **{v: ROUND for v in (3, 7, 8, 16)}, **{v: CONS for v in (12, 13, 14, 15, 17, 18, 19, 20, 21)}, 13: (.8, .08, .06), 15: (.7, .05, .05), 0: (.7, .07, .10)}
GLIDE = {9: (2, 7), 10: (3, 6), 11: (2, 6)}      # ow, oy, eye: two shapes in one sound
JAW = {1: .62, 2: 1.0, 3: .72, 4: .72, 5: .55, 6: .34, 7: .22, 8: .60, 12: .35, 13: .20, 14: .28, 15: .04, 16: .10, 17: .18, 18: .05, 19: .14, 20: .22, 21: 0, 0: 0}

def _ease(x): x = np.clip(x, 0, 1); return x*x*(3-2*x)
def track(vis, env, dur):
    """vis = [(centre, viseme, weight, length)], env = loudness at 50 Hz -> dict(shapes [n, 22], jaw [n], seal [n], teeth [n]) at 100 Hz, starting .3 s before the line"""
    n = int((dur+.8)*HZ)+1; t = np.arange(n)/HZ-.3+LEAD; S = np.zeros((n, 22)); D = np.full(n, 1e-6); J = np.zeros(n); seal = np.zeros(n); teeth = np.zeros(n); e = np.asarray(env if len(env) else [0], float); pk = max(.05, float(np.percentile(e, 92))); P = []
    for tc, v, w, d in vis:
        v = int(v)
        if v in GLIDE and d > .07: a, b = GLIDE[v]; P += [(tc-d*.22, a, w, d*.56), (tc+d*.30, b, w*.85, d*.40)]
        else: P.append((tc, GLIDE.get(v, (v,))[0], w, d))
    for tc, v, w, d in P:
        k, pre, post = KIND[v]; a, b = tc-d/2, tc+d/2; up = _ease((t-(a-pre))/(pre+d*.35)); dn = _ease(((b+post)-t)/(post+d*.35)); g = k*(np.minimum(up, dn)**1.2); D += g
        loud = float(np.interp(tc*50, np.arange(len(e)), e))/pk; stress = np.clip(.62+.45*loud, .55, 1.1) if v in JAW and v and v < 12 else 1; S[:, v] += g*w*stress; J += g*JAW[v]*stress
        # contact sounds: at least 50 ms of true closure, whatever surrounds them
        if v in (21, 18): h = max(d/2, .027); c = _ease((t-(tc-h-.045))/.045)*_ease(((tc+h+.042)-t)/.042); np.maximum(seal if v == 21 else teeth, c, out=seal if v == 21 else teeth)
    S /= np.maximum(D, .22)[:, None]; J /= np.maximum(D, .22); hold = (1-seal)*(1-.85*teeth); vowels = [i for i in range(22) if i not in (18, 21)]; S[:, vowels] *= hold[:, None]; J *= hold; S[:, 21] = np.maximum(S[:, 21]*(1-teeth), seal); S[:, 18] = np.maximum(S[:, 18]*(1-seal), teeth); S[:, 0] = 0
    first = min((q[0]-q[3]/2 for q in P if q[1]), default=0); breath = _ease((t-first+.26)/.14)*_ease((first+.03-t)/.09)*.16; J = np.maximum(J, breath); return dict(shapes=S, jaw=J, seal=seal, teeth=teeth)
def at(T, x):
    """state of the mouth x seconds into the line"""
    f = (x+.3)*HZ; i = int(np.floor(f)); n = len(T["jaw"])
    if i < 0 or i >= n-1: return np.zeros(22), 0.0, 0.0
    f -= i; g = lambda a: a[i]*(1-f)+a[i+1]*f; return g(T["shapes"]), float(g(T["jaw"])), float(max(g(T["seal"]), g(T["teeth"])))
