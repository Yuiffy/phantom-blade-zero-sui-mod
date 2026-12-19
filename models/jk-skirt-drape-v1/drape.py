"""Correct the lower front silhouette on the latest JK body."""
import shutil
import sys
from pathlib import Path

import numpy as np

CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(CODE.parent/'jk-skirt-stable-v1'))
import skirt as previous
from skirt import common,compose,package_verify,evaluate,decode,unpack,DT,read,write,sha,smooth

OLD=previous.WORK
WORK=common.REPO/'private/jk-skirt-drape-v1/fitted'
PERF=previous.PERF
BODY=previous.BODY
NAME='zzzzzzzzzzzzzzz_Sui_JKDrape1_17_P'
common.W=compose.W=package_verify.W=evaluate.W=WORK


def shape(p):
    x,y,z=p.T
    # Preserve clearance over the thighs. The excess depth is below this band.
    hem=smooth((104-z)/9)
    front=smooth((y+4)/12)
    q=p.copy()
    q[:,1]-=3.85*hem*front
    q[:,2]-=.95*hem*front
    return q


def patch(doc):
    positions,weights,_,detail=decode(doc)
    sec=detail['sections'][14]
    assert sec['cloth_index']==2 and sec['material']==14
    lo,count=sec['base_vertex'],sec['vertices']
    p=positions[lo:lo+count].astype(float)
    raw=bytearray(unpack(doc))
    at=detail['position_span']['offset']+12*lo
    raw[at:at+12*count]=shape(p).astype('<f4').tobytes()
    for at in [sec['cloth_map_spans'][0]['offset'],detail['gpu_cloth_mapping_span']['offset']+64*sec['gpu_mapping_offset']]:
        np.frombuffer(raw,DT,count=count,offset=at)['source'][:,3]=65535
    # Bias the lower front pleats towards the advancing thigh. The combined
    # thigh influence stays constant when both knees bend together.
    assert not detail['bone_indices_16_bit'] and not detail['bone_weights_16_bit']
    names=[b['name'] for b in read(PERF/'reference-bones.json')]
    local=[names[b] for b in sec['bone_map']]
    assert set(local)=={'pelvis','thigh_l','thigh_r'}
    L,R=local.index('thigh_l'),local.index('thigh_r')
    slots=detail['max_influences']
    at=detail['weight_span']['offset']+2*lo*slots
    skin=np.frombuffer(raw,'u1',count=2*count*slots,offset=at).reshape(count,2*slots)
    x,y,z=p.T
    shift=np.rint(255*.12*smooth((103-z)/4)*smooth((y+3)/12)*np.tanh(x/3)).astype(int)
    for j in np.flatnonzero(shift):
        old=weights[lo+j]
        quant=np.array([round(255*old.get(n,0)) for n in local])
        move=int(np.clip(shift[j],-quant[L],quant[R]))
        if move:
            quant[L]+=move
            quant[R]-=move
            assert quant.sum()==255
            order=np.argsort(-quant)
            skin[j]=0
            skin[j,:3]=order
            skin[j,slots:slots+3]=quant[order]
    # Transform tangent frames with the same smooth deformation as the pleats.
    at=detail['tangent_span']['offset']+8*lo
    packed=np.frombuffer(raw,'i1',count=count*8,offset=at).reshape(count,8)
    eps=.001
    jac=np.stack([(shape(p+v)-shape(p-v))/(2*eps) for v in np.eye(3)*eps],axis=2)
    changed=np.linalg.norm(shape(p)-p,axis=1)>1e-6
    for col,matrix in [(0,jac),(4,np.linalg.inv(jac).transpose(0,2,1))]:
        v=np.einsum('nij,nj->ni',matrix,packed[:,col:col+3]/127.)
        v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-8)
        packed[changed,col:col+3]=np.rint(127*v[changed]).clip(-127,127).astype('i1')
    return raw


def build():
    WORK.mkdir(parents=True,exist_ok=True)
    before=common.snapshot()
    source=compose.extract('before',[common.MODS])/BODY
    doc=compose.tojson('before',source)
    old=unpack(doc)
    ref=read(OLD/'native/installed.json')
    # Check the actual JK source; the separate beret outfit has its own mount.
    assert old==unpack(ref) and sha(source.with_suffix('.uexp'))==read(OLD/'build.json')['payload']
    payload=source.with_suffix('.uexp').read_bytes()
    assert payload.count(old)==1
    dest=WORK/'legacy'/BODY
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source,dest)
    dest.with_suffix('.uexp').write_bytes(payload.replace(old,patch(doc),1))
    folder=WORK/'container'
    folder.mkdir(exist_ok=True)
    utoc=folder/(NAME+'.utoc')
    retoc=common.diag.TOOLS/'retoc.exe'
    common.run('pack',[retoc,'to-zen','--version','UE5_6','--no-parallel',WORK/'legacy',utoc])
    listing=common.run('list',[retoc,'list','--path',utoc])
    assert [l.split()[-1].replace(chr(92),'/').removeprefix('../../../') for l in listing.splitlines() if l.strip().endswith('.uasset')]==[BODY]
    files=[dict(name=p.name,bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(folder.iterdir())]
    assert {r['name'] for r in files}=={NAME+e for e in ['.utoc','.ucas','.pak']}
    write(WORK/'build.json',dict(files=files,before=before,payload=sha(dest.with_suffix('.uexp'))))
    verify('final',[common.MODS,folder])


def verify(label,dirs):
    mesh=compose.extract(label,dirs)/BODY
    assert sha(mesh.with_suffix('.uexp'))==read(WORK/'build.json')['payload']
    doc=compose.tojson(label,mesh)
    assert unpack(doc)==patch(read(WORK/'native/before.json'))
    sec=decode(doc)[3]['sections'][14]
    assert all(i[3]==65535 for i in sec['cloth_maps'][0]['source'])
    for package,data in package_verify.cue(label,dirs).items():
        assert data==read(PERF/'independent/installed'/(common.relative_package(package)+'.json'))
    print(label,'verified',flush=True)


def replay():
    stage=WORK/'replay'
    stage.mkdir(exist_ok=True)
    shutil.copy2(PERF/'reference-bones.json',WORK/'reference-bones.json')
    for p in (PERF/'reduced-full').glob('*.json'):
        if p.name in {'selection.json','cloth-details.json'} or p.stem.split('-')[0] in {'walk','jog','crouch'}:
            shutil.copy2(p,stage/p.name)
    evaluate.evaluate('replay',WORK/'native/final.json')
    common.run('contacts',['D:/develop/Blender/blender-4.5.14-windows-x64/blender.exe','-b','-t','2','--python-exit-code','1','-P',CODE.parent/'jk-skirt-perf-v1/contacts_blender.py','--',stage])
    print([(r['file'],r['thigh_sum'],r['visible_lining_sum']) for r in read(stage/'contacts.json')['records']],flush=True)


if __name__=='__main__':
    build()
    replay()
