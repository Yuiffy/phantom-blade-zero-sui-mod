"""Screen stride poses for lower-hem weights before expensive packaged readback."""
from drape import *
from numba import njit
from scipy.spatial.transform import Rotation


@njit
def crosses(p, triangles, vertices, edges):
    hits=0
    for tri in triangles:
        a,b,c=p[tri[0]],p[tri[1]],p[tri[2]]
        u,v=b-a,c-a
        minimum=np.minimum(np.minimum(a,b),c)
        maximum=np.maximum(np.maximum(a,b),c)
        for edge in edges:
            e,f=vertices[edge[0]],vertices[edge[1]]
            if (min(e[0],f[0])>maximum[0] or max(e[0],f[0])<minimum[0] or
                min(e[1],f[1])>maximum[1] or max(e[1],f[1])<minimum[1] or
                min(e[2],f[2])>maximum[2] or max(e[2],f[2])<minimum[2]):
                continue
            delta=f-e
            normal=np.cross(delta,v)
            det=np.dot(u,normal)
            if abs(det)<1e-9:continue
            t=e-a
            s=np.dot(t,normal)/det
            if s<0 or s>1:continue
            n=np.cross(t,u)
            h=np.dot(delta,n)/det
            if h<0 or h+s>1:continue
            k=np.dot(v,n)/det
            if min(k,1-k)*np.linalg.norm(delta)>.015:hits+=1
    return hits


def screen():
    doc=read(OLD/'native/final.json')
    p,w,_,d=decode(doc);s=d['sections'][14];lo,n=s['base_vertex'],s['vertices']
    rest=p[lo:lo+n];x,y,z=rest.T
    names=['pelvis','thigh_l','thigh_r']
    weights=np.array([[row.get(b,0) for b in names] for row in w[lo:lo+n]])
    bones=read(PERF/'reference-bones.json')
    bone_ix=[[b['name'] for b in bones].index(name) for name in names]
    inv=np.linalg.inv(evaluate.matrices(bones))[bone_ix]
    source=PERF/'reduced-full'
    tests={}
    for profile in ['walk','jog','crouch']:
        sim=read(source/(profile+'-60.json'))
        with np.load(source/(profile+'-60-surface.npz')) as data:
            ids=data['ids'];faces=data['faces'];mats=data['materials'];oldpos=data['rest'];frames=data['frames']
            tris=np.searchsorted(np.arange(lo,lo+n),ids[faces[mats==14]])
            sock=faces[mats==17]
            edges=np.unique(np.sort(np.concatenate([sock[:,[0,1]],sock[:,[1,2]],sock[:,[2,0]]]),axis=1),axis=0)
            edges=edges[(oldpos[edges,2].min(1)>78)&(oldpos[edges,2].max(1)<111)]
            transforms=[]; selected=[]
            for j,(t,f) in enumerate(zip(data['times'],sim['frames'])):
                if not -.01<=t<=3.01:continue
                bs=np.array(f['component_bones'])[bone_ix]
                pose=np.tile(np.eye(4),(3,1,1));pose[:,:3,:3]=Rotation.from_quat(bs[:,3:]).as_matrix();pose[:,:3,3]=bs[:,:3]
                transforms.append(pose@inv);selected.append(j)
            tests[profile]=(np.array(transforms),frames[selected].astype(float),tris,edges)
    cases=[]
    for inset,gain in [(3.85,.08),(3.85,.10),(3.85,.12),(3.85,.13),(3.4,.085),(3.1,.075),(2.8,.065),(2.6,.06)]:
        q=shape(rest.astype(float))
        band=smooth((104-z)/9)*smooth((y+4)/12)
        q[:,1]+=(3.85-inset)*band
        influence=smooth((103-z)/4)*smooth((y+3)/12)
        share=weights.copy()
        shift=gain*influence*np.tanh(x/3)
        shift=np.clip(shift,-share[:,1],share[:,2])
        share[:,1]+=shift;share[:,2]-=shift
        score={}
        for profile,(T,frames,tris,edges) in tests.items():
            v=np.einsum('fbkj,vj,vb->fvk',T[:,:,:3,:3],q,share)+np.einsum('fbk,vb->fvk',T[:,:,:3,3],share)
            score[profile]=float(np.max(np.percentile((v-v[:1])[:,q[:,2]<97,2],95,axis=1))) if profile=='walk' else sum(crosses(pose,tris,frame,edges) for pose,frame in zip(v,frames))
        cases.append([inset,gain,score]);print(cases[-1],flush=True)
    write(WORK/'fit.json',cases)

if __name__=='__main__':
    screen()
