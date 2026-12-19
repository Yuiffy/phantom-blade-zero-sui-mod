from pathlib import Path
import runpy
import sys

import numba
import numpy as np
from PIL import Image,ImageDraw,ImageFont

rear=Path(__file__).resolve().parents[1]/'jk-skirt-rear-v1'
sys.path.insert(0,str(rear))
render=runpy.run_path(str(rear/'coverage.py'))
from drape import WORK,OLD,PERF,read,write,decode,sha


def review():
    textures=[]
    texroot=PERF.parent/'outfit-patterns-v1'
    for item in read(texroot/'preview-materials.json')['jk']:
        p=Path(item['path'])
        if p.name=='jk-before.png':
            p=texroot/'jk-after.png'
        with Image.open(p) as im:
            textures.append(np.array(im.convert('RGB').resize((1024,1024))))
    uv=np.load(PERF.parent/'jk-face-shape-v1/final.npz')['uv'][:,0]
    out=WORK/'side-comparison.jpg'
    sheet=Image.new('RGB',(980,468),'#fafafa')
    draw=ImageDraw.Draw(sheet)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',16)
    results={}
    for j,(name,label,folder) in enumerate([('old','上一版',OLD),('new','修正版',WORK)]):
        s=decode(read(folder/'native/final.json'))[3]['sections'][14]
        alpha=1-np.array(s['cloth_maps'][0]['source'])[:,3]/65535
        with np.load(folder/'replay/jog-60-surface.npz') as a:
            ix=np.searchsorted(a['ids'],np.arange(s['base_vertex'],s['base_vertex']+s['vertices']))
            positions=a['frames']
            select=(a['rest'][ix,2]<97)&(a['rest'][ix,1]>3)
            idle=positions[np.argmin(abs(a['times']))]
            per_stop=[]
            for t in [3.5,8.5,13.5]:
                frame=positions[np.argmin(abs(a['times']-t))]
                per_stop.append(float(np.linalg.norm(frame[ix]-idle[ix],axis=1).max()))
            stress=idle.copy()
            stress[ix,2]+=32*alpha
            cover={angle:render['view'](stress,a['faces'],a['materials'],angle,200,98)[2] for angle in [0,90,-90,145,180]}
            results[name]=dict(front_cm=float(idle[ix[select],1].max()),recovered_max_distance_cm=per_stop,shorts_pixels=cover)
            for i,(t,angle,title) in enumerate([(0,90,'起跑前'),(2.67,90,'跑步'),(3.5,90,'停下半秒'),(15.5,145,'停下后 · 斜前方')]):
                frame=positions[np.argmin(abs(a['times']-t))]
                im=render['picture'](a,frame,angle,98,textures,uv[a['ids']])
                sheet.paste(im.crop((38,48,300,270)).resize((245,206)),(245*i,j*234+27))
                draw.text((245*i+8,j*234+3),label+' · '+title,font=font,fill='black')
    sheet.save(out,quality=94)
    assert results['old']['front_cm']-results['new']['front_cm']>3.5
    assert max(results['new']['recovered_max_distance_cm'])<.05
    write(WORK/'review.json',dict(measured=results,preview_sha256=sha(out)))
    print(results)

if __name__=='__main__':
    review()
