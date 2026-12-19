"""Retouch the front pleats and couple the rear panel across the stride."""
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'jk-skirt-reference-drape'))
import author as previous
from author import common, compose, package_verify, evaluate, pipeline, decode, unpack, read, write, sha, smooth

OLD = previous.WORK
WORK = common.REPO/'private/jk-skirt-gait'
PERF = previous.PERF
NAME = 'zzzzzzzzzzzzzzzzz_Sui_JKSkirtGait1_20_P'


def adjust_texture(p, uv, faces):
    """Extend the clean fabric above the stripe, within each existing UV chart."""
    edges = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    graph = coo_matrix((np.ones(len(edges[0])), edges), shape=(len(p), len(p)))
    count, labels = connected_components(graph, directed=False)
    clean = faces[(p[faces, 2].min(1) > 94) & (p[faces, 2].max(1) < 100) & (p[faces, 1].mean(1) > 4)]
    centers = p[clean].mean(1)
    result = uv.copy()
    for n in range(count):
        ix = np.where(labels == n)[0]
        v = p[ix]
        if v[:, 1].max() < 2 or v[:, 2].max() < 100:
            continue
        tris = faces[labels[faces[:, 0]] == n]
        a, b = tris.ravel(), np.roll(tris, 1, axis=1).ravel()
        # Keep a small texture gradient above the clean middle band.
        for j in ix[v[:, 2] > 99]:
            h = 99 + min((p[j, 2]-99)*.045, .6)
            cross = (p[a, 2] < h) != (p[b, 2] < h)
            if not cross.any():
                # Tiny disconnected islands wholly under the waistband take
                # their swatch from the nearest clean pleat on the same side.
                donor = clean[np.argmin(np.linalg.norm(centers[:, :2]-v[:, :2].mean(0), axis=1))]
                midpoint = uv[donor].mean(0)
                result[ix] = midpoint + .15*(uv[donor[1]]-midpoint)*np.tanh((v[:, 2:3]-104)/4)
                break
            a0, b0 = a[cross], b[cross]
            t = ((h-p[a0, 2])/(p[b0, 2]-p[a0, 2]))[:, None]
            coords = p[a0]+t*(p[b0]-p[a0])
            tex = uv[a0]+t*(uv[b0]-uv[a0])
            # Track the same edge of the panel, even when a pleat is oblique.
            near = np.argmin(np.linalg.norm(coords[:, :2]-p[j, :2], axis=1))
            result[j] = tex[near]
    return result


def strength(p):
    rear = smooth((-p[:, 1]-3)/11)
    free = smooth((112-p[:, 2])/10)
    return rear*free


def shape(p):
    q = p.copy()
    x, y, z = p.T
    rear = smooth((-y-6)/10)
    # Tuck the bubble just under the cardigan and lower the rear hem.
    q[:, 1] += 1.3*rear*np.exp(-((z-99)/5.5)**2)
    q[:, 2] -= .95*rear*smooth((103-z)/10)
    return q


def influences(p, old, local):
    left, right, pelvis = (local.index(n) for n in ('thigh_l','thigh_r','pelvis'))
    target = old.copy()
    total = old[:, left]+old[:, right]
    target[:, left] = .30*total
    target[:, right] = .30*total
    target[:, pelvis] = 1-.60*total
    return (target-old)*strength(p)[:, None]


def soften(p):
    from scipy.spatial import cKDTree
    scale = np.ones(len(p))
    for step in read(WORK/'fit.json')['limits']:
        distance, _ = cKDTree(step['sites']).query(p)
        scale *= step['factor']+(1-step['factor'])*smooth(distance/3.8)
    return scale


def final_shape(p):
    q=p+(shape(p)-p)*soften(p)[:,None]
    x,y,z=p.T
    # Leave a sliver of clearance at the tucked-in shirt's lower edge.
    q[:,1]+=.75*smooth((y-2)/3)*smooth((15-abs(x))/6)*np.exp(-((z-103.7)/2.4)**2)
    return q


def patch(doc):
    pos, weights, indices, details = decode(doc)
    s = details['sections'][14]
    assert s['material'] == 14 and s['cloth_index'] == 2
    lo, n = s['base_vertex'], s['vertices']
    p = pos[lo:lo+n].astype(float)
    faces = indices[s['base_index']:s['base_index']+3*s['triangles']].reshape(-1,3)-lo
    raw = bytearray(unpack(doc))
    previous.reshape(raw, details, s, p, final_shape)
    bones = read(PERF/'reference-bones.json')
    local = [bones[i]['name'] for i in s['bone_map']]
    orig = np.array([[w.get(b, 0) for b in local] for w in weights[lo:lo+n]])
    delta = influences(p, orig, local)*soften(p)[:, None]
    slots = details['max_influences']
    skin = np.frombuffer(raw, 'u1', count=2*slots*n, offset=details['weight_span']['offset']+2*lo*slots).reshape(n,2*slots)
    for j in np.flatnonzero(np.max(abs(delta), axis=1)>1e-9):
        values = orig[j]+delta[j]
        order = np.argsort(-values)
        ints = np.rint(values[order]*255).astype(int)
        ints[0] += 255-sum(ints)
        skin[j] = 0
        skin[j,:3], skin[j,slots:slots+3] = order, ints
    assert details['uv_span']['bytes']==len(pos)*4
    uv = np.frombuffer(raw,'<f2',count=2*n,offset=details['uv_span']['offset']+lo*4).reshape(n,2)
    uv[:] = adjust_texture(p, uv.astype(float), faces)
    return raw


def configure():
    pipeline.OLD, pipeline.WORK, pipeline.NAME, pipeline.patch = OLD, WORK, NAME, patch
    common.W = compose.W = package_verify.W = evaluate.W = WORK


if __name__ == '__main__':
    configure()
    pipeline.build()
    pipeline.replay()
