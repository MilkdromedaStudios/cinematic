"""Real hair: reads the direction of the strands painted on a hair mesh and grows ray-traced curves along it."""
import math
import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

def _blur(a, s):
    h, w = a.shape; fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.rfftfreq(w)[None]; return np.fft.irfft2(np.fft.rfft2(a)*np.exp(-2*(math.pi*s)**2*(fx*fx+fy*fy)), s=(h, w))
def field(path, n=512):
    """-> cos 2a, sin 2a, confidence and alpha of the painted strands; row 0 is the bottom of the UV space"""
    from PIL import Image
    with Image.open(path) as im: a = np.asarray(im.convert("RGBA").resize((n, n)), float)[::-1]/255
    al = a[..., 3]; l = a[..., :3].mean(-1); m = _blur(al, 6)+1e-3; l = np.where(al > .3, l, _blur(l*al, 6)/m); l = l-_blur(l, 9); gy, gx = np.gradient(_blur(l, .9))
    xx, yy, xy = (_blur(q*al, 5) for q in (gx*gx, gy*gy, gx*gy)); d = np.hypot(xx-yy, 2*xy); return -(xx-yy)/(d+1e-12), -2*xy/(d+1e-12), d/(xx+yy+1e-12), al

def _noise(p, f, seed):
    """smooth 3-vector noise from a few random waves"""
    r = np.random.default_rng(seed); o = np.zeros_like(p)
    for _ in range(5): k = r.normal(size=(3, 3))*f; o += np.sin(p@k.T+r.uniform(0, 6.28, 3))
    return o/2.6

def axes(V, T, N, A, reach=.012):
    """strand direction from the shape alone: a lock is a tube, and its axis is the direction its normals never point in"""
    from mathutils.kdtree import KDTree
    c = V[T].mean(1); k = KDTree(len(c)); [k.insert(q, i) for i, q in enumerate(c)]; k.balance(); D = np.zeros_like(c)
    for i, q in enumerate(c): j = [x[1] for x in k.find_range(q, reach)]; w = N[j]*A[j][:, None]**.5; D[i] = np.linalg.eigh(w.T@w)[1][:, 0]
    D -= N*(D*N).sum(1)[:, None]; return D/(np.linalg.norm(D, axis=1)[:, None]+1e-12)

def grow(o, tex, count=26000, length=.085, body=None, seed=3, steps=9, lift=.0028, frizz=.0012, radius=.00013):
    """-> (points [n, steps, 3], radii, colour variation, start triangle, barycentric) in the space of the mesh"""
    me = o.data; me.calc_loop_triangles(); T = np.empty(len(me.loop_triangles)*3, int); me.loop_triangles.foreach_get("vertices", T); T = T.reshape(-1, 3); Lp = np.empty(len(me.loop_triangles)*3, int); me.loop_triangles.foreach_get("loops", Lp); Lp = Lp.reshape(-1, 3)
    V = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", V); V = V.reshape(-1, 3); uv = np.empty(len(me.loops)*2); me.uv_layers[0].data.foreach_get("uv", uv); U = uv.reshape(-1, 2)[Lp]; P = V[T]
    e1, e2 = P[:, 1]-P[:, 0], P[:, 2]-P[:, 0]; N = np.cross(e1, e2); A = np.linalg.norm(N, axis=1)/2; N /= 2*A[:, None]+1e-12; d1, d2 = U[:, 1]-U[:, 0], U[:, 2]-U[:, 0]; det = d1[:, 0]*d2[:, 1]-d1[:, 1]*d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    Pu = (e1*d2[:, 1:]-e2*d1[:, 1:])/det[:, None]; Pv = (e2*d1[:, :1]-e1*d2[:, :1])/det[:, None]; C2, S2, conf, al = field(tex); n = al.shape[0]; flat = axes(V, T, N, A) if conf[al > .45].mean() < .2 else None; bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(t) for t in T])
    def sample(tri, p):
        a, b, c = P[tri, 0], e1[tri], e2[tri]; q = p-a; bb, cc, bc = (b*b).sum(1), (c*c).sum(1), (b*c).sum(1); qb, qc = (q*b).sum(1), (q*c).sum(1); D = bb*cc-bc*bc+1e-18; s = np.clip((cc*qb-bc*qc)/D, 0, 1); t = np.clip((bb*qc-bc*qb)/D, 0, 1)
        w = U[tri, 0]+s[:, None]*d1[tri]+t[:, None]*d2[tri]; i, j = np.clip((w[:, 1] % 1.000001*n).astype(int), 0, n-1), np.clip((w[:, 0] % 1.000001*n).astype(int), 0, n-1); g = .5*np.arctan2(S2[i, j], C2[i, j]); d = np.cos(g)[:, None]*Pu[tri]+np.sin(g)[:, None]*Pv[tri]
        if flat is not None: return flat[tri], al[i, j], np.full(len(tri), .7)
        return d/(np.linalg.norm(d, axis=1)[:, None]+1e-12), al[i, j], conf[i, j]
    r = np.random.default_rng(seed); tri = r.choice(len(T), int(count*1.25), p=A/A.sum()); a, b = r.random(len(tri)), r.random(len(tri)); f = a+b > 1; a[f], b[f] = 1-a[f], 1-b[f]; p0 = P[tri, 0]+a[:, None]*e1[tri]+b[:, None]*e2[tri]; d0, alpha, _ = sample(tri, p0); ok = np.nonzero(alpha > .45)[0][:count]; tri, p0, d0, bary = tri[ok], p0[ok], d0[ok], np.stack((a, b), 1)[ok]
    m = len(tri); L = length*r.uniform(.45, 1.15, m); h = L/(steps-1); half = steps//2; X = np.empty((m, steps, 3)); Nn = np.empty((m, steps, 3)); X[:, half] = p0; Nn[:, half] = N[tri]; off = np.zeros((m, steps))
    for sg in (1, -1):
        p, t, d = p0.copy(), tri.copy(), d0*sg; live = np.ones(m, bool)
        for k in range(1, steps-half if sg > 0 else half+1):
            q = p+d*h[:, None]; hit = [bvh.find_nearest(v) for v in q]; s = np.array([x[0] for x in hit]); t2 = np.array([x[2] for x in hit]); gap = np.linalg.norm(q-s, axis=1); g, al2, cf = sample(t2, s); live &= (gap < h*.45)
            g *= np.where((g*d).sum(1) < 0, -1, 1)[:, None]; w = np.clip(cf, .1, .75)[:, None]; w = np.where(live[:, None] & (al2 > .3)[:, None], w, 0); nd = d*(1-w)+g*w; nn = N[t2]; keep = live[:, None]; p = np.where(keep, s, p+d*h[:, None]*.35+np.array((0, 0, -.0004))); d = np.where(keep, nd/(np.linalg.norm(nd, axis=1)[:, None]+1e-12), d); t = np.where(live, t2, t); X[:, half+sg*k] = p; Nn[:, half+sg*k] = np.where(keep, nn, Nn[:, half+sg*(k-1)])
    if body is not None:      # normals point away from the skin
        ctr = np.array(body); fl = ((X-ctr)*Nn).sum(-1) < 0; Nn[fl] *= -1
    x = np.linspace(-1, 1, steps); layer = r.beta(1.4, 1.8, m)*lift-.0004; fly = r.random(m) < .02; layer[fly] += r.uniform(.002, .009, fly.sum()); clump = _noise(X.reshape(-1, 3), 90, seed)[:, 0].reshape(m, steps)*lift*.45; Of = layer[:, None]*(1-.35*x*x)+clump; X = X+Nn*np.clip(Of, -.0006, None)[..., None]
    X += _noise(X.reshape(-1, 3)+r.normal(size=(m, 1, 3)).repeat(steps, 1).reshape(-1, 3)*.02, 120, seed+1).reshape(X.shape)*frizz*(.35+np.abs(x))[None, :, None]; J = r.normal(size=(m, 1, 3))*.0006; X += J*x[None, :, None]
    R = radius*r.uniform(.7, 1.25, m)[:, None]*(1-.72*np.abs(x)**2.2)[None]; return X, R, r.random(m), tri, bary

def curves(name, X, R, rnd, m):
    c = bpy.data.hair_curves.new(name); n, k, _ = X.shape; c.add_curves([k]*n); c.attributes["position"].data.foreach_set("vector", X.astype("f4").ravel())
    a = c.attributes.get("radius") or c.attributes.new("radius", "FLOAT", "POINT"); a.data.foreach_set("value", R.astype("f4").ravel()); a = c.attributes.new("rnd", "FLOAT", "CURVE"); a.data.foreach_set("value", rnd.astype("f4")); c.materials.append(m); return bpy.data.objects.new(name, c)

def to_bone(h, rig, bone):
    """short hair moves with the head as one rigid piece: nothing to recompute per frame"""
    h.parent = rig; h.parent_type = "BONE"; h.parent_bone = bone; b = rig.data.bones[bone]; h.matrix_parent_inverse = (b.matrix_local@Matrix.Translation((0, b.length, 0))).inverted()

def to_surface(h, o, rig, tri, bary):
    """long hair follows the skinned mesh: every strand rides on the triangle it starts from"""
    me = o.data; me.calc_loop_triangles(); n = len(me.polygons); g = math.ceil(math.sqrt(n)); u = me.uv_layers.new(name="ride"); q = np.zeros((len(me.loops), 2)); LT = me.loop_triangles; C = np.empty((len(LT), 3, 2))
    for p in me.polygons:      # every face gets its own cell, so a place on the mesh has exactly one coordinate
        i, j = p.index % g, p.index//g; k = p.loop_total
        for a, l in enumerate(p.loop_indices): w = 2*math.pi*a/k; q[l] = ((i+.5+.45*math.cos(w))/g, (j+.5+.45*math.sin(w))/g)
    u.data.foreach_set("uv", q.ravel())
    for t in LT: C[t.index] = q[list(t.loops)]
    a, b = np.clip(bary, .02, .96).T; s = a+b > .97; a, b = np.where(s, a*.9/(a+b), a), np.where(s, b*.9/(a+b), b); c = C[tri, 0]+a[:, None]*(C[tri, 1]-C[tri, 0])+b[:, None]*(C[tri, 2]-C[tri, 0]); x = h.data.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE"); x.data.foreach_set("vector", c.astype("f4").ravel())
    o.add_rest_position_attribute = True; h.data.surface = o; h.data.surface_uv_map = "ride"; h.parent = rig; T = bpy.data.node_groups.new("follow", "GeometryNodeTree"); T.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); T.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    i, d, e = T.nodes.new("NodeGroupInput"), T.nodes.new("GeometryNodeDeformCurvesOnSurface"), T.nodes.new("NodeGroupOutput"); T.links.new(i.outputs[0], d.inputs[0]); T.links.new(d.outputs[0], e.inputs[0]); m = h.modifiers.new("follow", "NODES"); m.node_group = T

def material(color, grey=0.0):
    m = bpy.data.materials.new("strands"); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); N = t.nodes.new; out = N("ShaderNodeOutputMaterial"); h = N("ShaderNodeBsdfHairPrincipled"); at = N("ShaderNodeAttribute"); at.attribute_name = "rnd"; ramp = N("ShaderNodeValToRGB"); c = np.array(color)
    e = ramp.color_ramp.elements; e[0].position = 0; e[0].color = (*np.clip(c*.62, 0, 1), 1); e[1].position = 1; e[1].color = (*np.clip(c*1.35, 0, .95), 1)
    if grey: q = e.new(1-grey); q.color = (*np.clip(c*1.2, 0, 1), 1); e[-1].color = (.62, .60, .57, 1)
    h.parametrization = "COLOR"; h.inputs["Roughness"].default_value = .32; h.inputs["Radial Roughness"].default_value = .45; h.inputs["Coat"].default_value = 0; h.inputs["IOR"].default_value = 1.2+.3*float(np.clip((c.mean()-.02)/.25, 0, 1)); h.inputs["Random Roughness"].default_value = .2; t.links.new(at.outputs["Fac"], ramp.inputs[0]); t.links.new(ramp.outputs[0], h.inputs["Color"]); t.links.new(h.outputs[0], out.inputs[0]); return m
