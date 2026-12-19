"""Shape the full pleat envelope from below the cardigan to the striped hem."""
import sys
from pathlib import Path
import numpy as np

CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(CODE.parent/'jk-skirt-drape-v1'))
import drape as pipeline
from drape import common,compose,package_verify,evaluate,decode,unpack,read,write,sha,smooth

OLD=pipeline.WORK
WORK=common.REPO/'private/jk-skirt-reference-drape/finished'
PERF=pipeline.PERF
NAME='zzzzzzzzzzzzzzzz_Sui_JKSkirtPleats1_19_P'


def silhouette(p):
    x,y,z=p.T
    # The original side edges sit ~6 cm higher than the centre. Lengthen
    # the side pleats while the centre keeps the short cut of the drawing.
    side=np.clip(abs((x+.35)/26),0,1)**1.65
    rear=smooth((-y-3)/12)
    side_hem=89.5+5.9*side+1.9*rear*(1-side)
    skirt_length=smooth((112-z)/(112-side_hem))
    envelope=smooth((111-z)/10)
    q=p.copy()
    lower=smooth((102-z)/9)
    q[:,0]=-.35+(x+.35)*(1-(.09+.045*lower)*envelope)
    depth=.16*(1-rear)+(.045+.12*lower)*rear
    q[:,1]=-5+(y+5)*(1-depth*envelope)
    q[:,2]-=skirt_length*(.4+4.8*side+1.9*rear*(1-side))
    q[:,1]+=.45*smooth((y+1)/8)*smooth((96-q[:,2])/4)
    return q


def lining_shape(p):
    x,y,z=p.T
    rear=smooth((-y-2)/9)
    lower=smooth((115-z)/12)
    q=p.copy()
    q[:,1]+=2.4*rear*lower
    q[:,0]-=(x+.35)*.055*lower
    q[:,2]+=.8*rear*lower
    return q


def reshape(raw,detail,section,p,shape):
    count=len(p)
    lo=section['base_vertex']
    offset=detail['position_span']['offset']+12*lo
    points=shape(p)
    raw[offset:offset+12*count]=points.astype('<f4').tobytes()
    jac=np.stack([(shape(p+v)-shape(p-v))/.002 for v in np.eye(3)*.001],axis=2)
    assert np.linalg.det(jac).min()>.2
    packed=np.frombuffer(raw,'i1',count=8*count,offset=detail['tangent_span']['offset']+8*lo).reshape(count,8)
    changed=np.linalg.norm(points-p,axis=1)>1e-6
    for col,matrix in [(0,jac),(4,np.linalg.inv(jac).transpose(0,2,1))]:
        v=np.einsum('nij,nj->ni',matrix,packed[:,col:col+3]/127.)
        v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-8)
        packed[changed,col:col+3]=np.rint(127*v[changed]).astype('i1')
    return points


def patch(doc):
    points,weights,_,detail=decode(doc)
    sec=detail['sections'][14]
    assert sec['material']==14 and sec['cloth_index']==2
    assert all(row[3]==65535 for row in sec['cloth_maps'][0]['source'])
    lo,count=sec['base_vertex'],sec['vertices']
    p=points[lo:lo+count].astype(float)
    raw=bytearray(unpack(doc))
    from scipy.spatial import cKDTree
    q=reshape(raw,detail,sec,p,silhouette)
    # Match the leg beneath each pleat; ease the change across the centre seam.
    names=[b['name'] for b in read(PERF/'reference-bones.json')]
    local=[names[b] for b in sec['bone_map']]
    L,R=local.index('thigh_l'),local.index('thigh_r')
    slots=detail['max_influences']
    assert not detail['bone_indices_16_bit'] and not detail['bone_weights_16_bit']
    packed=np.frombuffer(raw,'u1',count=2*count*slots,offset=detail['weight_span']['offset']+2*lo*slots).reshape(count,2*slots)
    lining=detail['sections'][8]
    start=lining['base_vertex']
    src=points[start:start+lining['vertices']]
    assert lining['material']==8 and lining['cloth_index']==-1
    reshape(raw,detail,lining,src.astype(float),lining_shape)
    # Treat the torso influence of the concealed upper edge as pelvis here.
    skin=np.array([[row.get(b,0) for b in local] for row in weights[start:start+len(src)]])
    skin[:,local.index('pelvis')]+=1-skin.sum(1)
    dist,ix=cKDTree(src).query(q,k=20)
    kernel=np.exp(-(dist-dist[:,:1])**2/4)
    nearest=(skin[ix]*kernel[:,:,None]).sum(1)/kernel.sum(1)[:,None]
    left=smooth((q[:,0]+4)/8)
    balance=(.115+.022*smooth((13-abs(q[:,0]))/5))*smooth((q[:,1]+7)/9)
    left=balance+(1-2*balance)*left
    legs=np.zeros_like(nearest);legs[:,L]=left;legs[:,R]=1-left
    low=smooth((104-q[:,2])/5)[:,None]
    target=low*legs+(1-low)*nearest
    mix=smooth((112-q[:,2])/6)[:,None]
    old=np.array([[row.get(b,0) for b in local] for row in weights[lo:lo+count]])
    rear=smooth((-q[:,1]-3)/10)[:,None]
    target+=.82*rear*smooth((q[:,2]-92)/7)[:,None]*(old-target)
    out=old+(target-old)*mix
    for j in np.flatnonzero(mix[:,0]):
        quant=np.rint(out[j]*255).astype(int)
        order=np.argsort(-out[j]);quant[order[0]]+=255-quant.sum()
        packed[j]=0;packed[j,:3]=order;packed[j,slots:slots+3]=quant[order]
    return raw


def configure():
    pipeline.OLD,pipeline.WORK,pipeline.NAME,pipeline.patch=OLD,WORK,NAME,patch
    common.W=compose.W=package_verify.W=evaluate.W=WORK


if __name__=='__main__':
    configure()
    pipeline.build()
    pipeline.replay()
