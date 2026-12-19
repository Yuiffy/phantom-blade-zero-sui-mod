from pathlib import Path
import sys
import numba
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'jk-skirt-reference-drape'))
from review import render
from garment import WORK, OLD, PERF, read, write, sha, unpack, decode


def review():
    textures = []
    folder = PERF.parent/'outfit-patterns-v1'
    for row in read(folder/'preview-materials.json')['jk']:
        src = Path(row['path'])
        if src.name=='jk-before.png':
            src = folder/'jk-after.png'
        with Image.open(src) as im:
            textures.append(np.array(im.convert('RGB').resize((2048,2048))))
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',17)
    sheet=Image.new('RGB',(660,450),'white')
    draw=ImageDraw.Draw(sheet)
    motion=[]
    measures={}
    for col,(label,source) in enumerate([('上一版',OLD),('修正版',WORK)]):
        doc=read(source/'native/final.json')
        p,_,_,d=decode(doc)
        uv=np.frombuffer(unpack(doc),'<f2',offset=d['uv_span']['offset'],count=2*len(p)).reshape(-1,2).astype(float)
        with np.load(source/'replay/jog-60-surface.npz') as a:
            f=a['frames'];times=a['times'];faces=a['faces'];m=a['materials'];uv=uv[a['ids']]
            geo=a['rest']
            panel=np.unique(faces[m==14]);rest=f[np.argmin(abs(times))]
            # Same vertex IDs on either version, selected from the baseline.
            if col==0:
                back=panel[(geo[panel,1]<-13)&(geo[panel,2]<99)]
                left=back[(geo[back,0]>4)&(geo[back,0]<17)]
                right=back[(geo[back,0]<-4)&(geo[back,0]>-17)]
                ridge=panel[(geo[panel,1]<-16)&(abs(geo[panel,2]-99)<2)]
            dx=f-rest
            gap=dx[:,left].mean(1)-dx[:,right].mean(1)
            diff=np.linalg.norm(gap,axis=1)
            if col==0:
                step=np.argmax(np.where((times>1)&(times<3),diff,0))
            measures[label]=dict(max_stride_difference_cm=float(diff[(times>1)&(times<3)].max()),
                                  low_back_depth_cm=float(rest[ridge,1].mean()))
            for row,(angle,frame,title) in enumerate([(180,rest,'前腰'),(15,f[step],'后摆 · 同一跑步相位')]):
                panel_im=render['picture'](a,frame,angle,100,textures,uv).crop((35,72,305,232)).resize((330,196))
                sheet.paste(panel_im,(330*col,225*row+26))
                draw.text((330*col+8,225*row+2),label+' · '+title,font=font,fill='black')
            stills=[]
            for j in np.where((times>=1)&(times<=3.51))[0]:
                im=render['picture'](a,f[j],15,100,textures,uv)
                stills.append(im.crop((35,72,305,249)))
            motion.append(stills)
    out=WORK/'comparison.jpg';sheet.save(out,quality=96)
    frames=[]
    for before,after in zip(*motion):
        f=Image.new('RGB',(540,207),'white')
        f.paste(before,(0,30));f.paste(after,(270,30))
        draw=ImageDraw.Draw(f)
        draw.text((8,3),'上一版 · 离线跑步',font=font,fill='black')
        draw.text((278,3),'修正版 · 同一动作',font=font,fill='black')
        frames.append(f)
    gif=WORK/'run-comparison.gif'
    frames[0].save(gif,save_all=True,append_images=frames[1:],loop=0,duration=165,disposal=2)
    write(WORK/'review.json',dict(measured=measures,image=sha(out),animation=sha(gif)))
    print(measures)


if __name__=='__main__':
    review()
