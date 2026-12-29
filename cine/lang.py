"""Scene-code parser. Turns text into a flat list of statements; plan.py gives them meaning.

The language is line based. `#` starts a comment, `;;` separates statements on one line,
`define NAME ... end` + `use NAME k=v` are text macros ($k is substituted).
"""
import os, re, shlex

class SceneError(Exception):
    def __init__(s, msg, line=None, src=None):
        s.line, s.src = line, src
        super().__init__((f"{src or 'scene code'}, line {line}: " if line else "") + msg)

SAY = re.compile(r"^([A-Za-z_][\w]*)\s*((?:\([^)]*\)\s*)*):\s+(.+)$")
KEYWORDS = {"movie", "cast", "scene", "shot", "cut", "prop", "fx", "sfx", "music", "title", "sub", "light", "wait", "hold", "fade", "extras",
            "move", "set", "include", "define", "end", "use", "amb"}

def _strip_comment(l):
    out, q = [], None
    for i, c in enumerate(l):
        if q:
            q = None if c == q else q
        elif c == '"':
            q = c
        elif c == "#" and (i == 0 or l[i-1].isspace()) and not re.match(r"#[0-9a-fA-F]{6}\b", l[i:]):
            break
        out.append(c)
    return "".join(out).rstrip()

def _tokens(s, ln, src):
    lex = shlex.shlex(s, posix=True); lex.whitespace_split = True; lex.commenters = ""; lex.quotes = '"'; lex.escape = ""
    try:
        return list(lex)
    except ValueError:
        raise SceneError('missing closing quote (")', ln, src)

def _split(toks):
    pos, kw = [], {}
    for t in toks:
        m = re.match(r"^([A-Za-z_]\w*)=(.*)$", t, re.S)
        if m: kw[m[1]] = m[2]
        else: pos.append(t)
    return pos, kw

def expand(text, src="scene code", base=None, macros=None, depth=0):
    """yield (line_no, src, statement) with includes and macros expanded"""
    macros = {} if macros is None else macros
    if depth > 12: raise SceneError("include/use nested too deeply (is it recursive?)", 1, src)
    name, body = None, []
    for ln, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        l = _strip_comment(raw).strip()
        if name is not None:
            if l == "end": macros[name] = "\n".join(body); name = None
            else: body.append(raw)
            continue
        if not l: continue
        for st in (x.strip() for x in l.split(";;")):
            if not st: continue
            w = st.split(None, 1)
            if w[0] == "define":
                if len(w) < 2: raise SceneError("define needs a name", ln, src)
                name, body = w[1].strip(), []
            elif w[0] == "include":
                p = os.path.join(base or ".", w[1].strip().strip('"').replace("\\", "/")) if len(w) > 1 else ""
                if not os.path.isfile(p): raise SceneError(f"include file not found: {p}", ln, src)
                with open(p, encoding="utf-8") as f: yield from expand(f.read(), os.path.basename(p), os.path.dirname(p), macros, depth+1)
            elif w[0] == "use":
                pos, kw = _split(_tokens(st, ln, src)[1:])
                if not pos or pos[0] not in macros: raise SceneError(f"no macro named '{pos[0] if pos else ''}'", ln, src)
                t = macros[pos[0]]
                for k in sorted(kw, key=len, reverse=True): t = t.replace("$"+k, kw[k])
                yield from expand(t, f"{src}:{pos[0]}", base, macros, depth+1)
            else: yield ln, src, st
    if name is not None: raise SceneError(f"define '{name}' has no matching end", None, src)

def parse(text, src="scene code", base=None):
    """-> list of dicts: {op, args, kw, line, src, at, block}"""
    out = []
    for ln, sr, st in expand(text, src, base):
        at = None; block = False
        m = re.match(r"^@(\+?[\d.]+)\s+(.*)$", st)
        if m: at, st = m[1], m[2]
        head = st.split(None, 1)[0]
        m = SAY.match(st)
        if m and m[1].lower() not in KEYWORDS:
            tags = re.findall(r"\(([^)]*)\)", m[2]); txt = m[3].strip(); kw = {}
            e = re.search(r"\s*\[([^\]]*)\]\s*$", txt)
            if e: txt = txt[:e.start()]; tags.append(e[1])
            words = []
            for w in ",".join(tags).split(","):
                w = w.strip()
                if "=" in w: k, v = w.split("=", 1); kw[k.strip()] = v.strip()
                elif w: words.append(w.lower())
            out.append(dict(op="say", args=[m[1], txt], tags=words, kw=kw, line=ln, src=sr, at=at, block=True)); continue
        toks = _tokens(st, ln, sr)
        if toks[-1] == "!": block = True; toks.pop()
        elif toks[-1].endswith("!") and "=" not in toks[-1] and '"' not in st: block = True; toks[-1] = toks[-1][:-1]
        pos, kw = _split(toks[1:])
        if head in KEYWORDS: out.append(dict(op=head, args=pos, kw=kw, line=ln, src=sr, at=at, block=block))
        else:
            if not pos or pos[0].startswith("("): raise SceneError(f"don't understand '{st}'. Did you mean '{head}: some dialogue' or '{head} walk 1,0'?", ln, sr)
            out.append(dict(op="do", args=[head]+pos, kw=kw, line=ln, src=sr, at=at, block=block))
    return out
