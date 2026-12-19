import json,sys
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree

work=Path(sys.argv[-1])
cloth=np.load(work/'cloth.npz')
p,q,w,delta,tri=(cloth[k] for k in ('p','q','w','delta','tri'))
faces=tri.tolist()
probes=[]
for path in sorted(work.glob('probe-*.npz')):
    data=np.load(path)
    target=data['tri'].tolist()
    for frame,t in zip(data['frame'],data['transforms']):
        probes.append((BVHTree.FromPolygons(frame,target,all_triangles=True),t))


def hits(points,weights):
    bad=set()
    for tree,t in probes:
        v=np.einsum('bkj,vj,vb->vk',t[:,:3,:3],points,weights)+weights@t[:,:3,3]
        cloth_tree=BVHTree.FromPolygons(v,faces,all_triangles=True)
        bad.update(a for a,b in cloth_tree.overlap(tree))
    return bad


base=hits(p,w)
limits=[]
scale=np.ones(len(p))
for step in range(40):
    new=w+delta*scale[:,None]
    quant=np.rint(new*255)
    quant[np.arange(len(w)),np.argmax(new,axis=1)]+=255-quant.sum(1)
    touched=hits(p+(q-p)*scale[:,None],quant/255)-base
    if not touched:
        break
    seeds=p[np.unique(tri[sorted(touched)])]
    distance=np.linalg.norm(p[:,None,:]-seeds,axis=2).min(1)
    t=np.clip(distance/3.8,0,1)
    factor=.78 if step<24 else 0.
    scale*=factor+(1-factor)*t*t*(3-2*t)
    limits.append(dict(sites=seeds.tolist(),factor=factor))
else:
    raise ValueError('Could not recover previous clearance')
(work/'fit.json').write_text(json.dumps(dict(limits=limits,rounds=step,
           original_overlap_faces=len(base),changed_fraction=float(np.mean(scale>0)))))
