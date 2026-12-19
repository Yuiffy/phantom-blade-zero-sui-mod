"""Fit the proposed rear panel against the existing gait and crouch captures."""
import numpy as np
from scipy.spatial.transform import Rotation
from garment import OLD, WORK, PERF, common, configure, decode, influences, read, shape
from garment import evaluate
from pathlib import Path


def fit():
    configure()
    pos, weights, indices, details = decode(read(OLD/'native/installed.json'))
    sec = details['sections'][14]
    lo, size = sec['base_vertex'], sec['vertices']
    p = pos[lo:lo+size].astype(float)
    tri = indices[sec['base_index']:sec['base_index']+3*sec['triangles']].reshape(-1,3)-lo
    bones = read(PERF/'reference-bones.json')
    bone_ids = sec['bone_map']
    local = [bones[b]['name'] for b in bone_ids]
    w = np.array([[row.get(b,0) for b in local] for row in weights[lo:lo+size]])
    inv = np.linalg.inv(evaluate.matrices(bones))[bone_ids]
    np.savez(WORK/'cloth.npz', p=p, q=shape(p), w=w, delta=influences(p,w,local), tri=tri)
    for path in (OLD/'replay').glob('*-surface.npz'):
        sim = read(path.with_name(path.name.replace('-surface.npz','.json')))
        with np.load(path) as data:
            selected = np.where((data['times']>=0)&(data['times']<=3.01))[0]
            faces = data['faces'][np.isin(data['materials'],[8,17])]
            fz = data['rest'][faces,2]
            faces = faces[(fz.min(1)<113)&(fz.max(1)>80)]
            ix, faces = np.unique(faces, return_inverse=True)
            transient = data['frames'][selected][:,ix]
        transforms = []
        for j in selected:
            b = np.array(sim['frames'][j]['component_bones'])[bone_ids]
            pose = np.repeat(np.eye(4)[None],3,axis=0)
            pose[:,:3,:3], pose[:,:3,3] = Rotation.from_quat(b[:,3:]).as_matrix(), b[:,:3]
            transforms.append(pose@inv)
        np.savez(WORK/('probe-'+path.stem+'.npz'), frame=transient, tri=faces.reshape(-1,3), transforms=transforms)
    common.run('fit', ['D:/develop/Blender/blender-4.5.14-windows-x64/blender.exe','-b','-t','2',
               '--python-exit-code','1','-P',Path(__file__).with_name('fit_blender.py'),'--',WORK])


if __name__=='__main__':
    fit()
