"""Compare the installed baseline and this cooked skirt to the outfit art."""
import runpy
import sys
from pathlib import Path

import numba  # Import before adding the directory containing coverage.py
import numpy as np
from PIL import Image, ImageDraw, ImageFont

rear = Path(__file__).resolve().parents[1] / 'jk-skirt-rear-v1'
sys.path.insert(0, str(rear))
render = runpy.run_path(str(rear/'coverage.py'))
from author import OLD, PERF, WORK, read, sha, write


def slice_width(points, triangles, height):
    tri = points[triangles]
    a = tri.reshape(-1, 3)
    b = np.roll(tri, -1, axis=1).reshape(-1, 3)
    hit = (a[:, 2] < height) != (b[:, 2] < height)
    a, b = a[hit], b[hit]
    x = a[:, 0] + (b[:, 0]-a[:, 0])*(height-a[:, 2])/(b[:, 2]-a[:, 2])
    return float(np.ptp(x))


def review():
    materials = PERF.parent/'outfit-patterns-v1'
    textures = []
    for item in read(materials/'preview-materials.json')['jk']:
        path = Path(item['path'])
        if path.name == 'jk-before.png':
            path = materials/'jk-after.png'
        with Image.open(path) as im:
            textures.append(np.array(im.convert('RGB').resize((1024, 1024))))
    uv = np.load(PERF.parent/'jk-face-shape-v1/final.npz')['uv'][:, 0]
    tile = (280, 178)
    sheet = Image.new('RGB', (840, 660), 'white')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 17)
    for i, label in enumerate(['参考图', '上一版 · 停下半秒', '新版 · 停下半秒']):
        draw.text((280*i+9, 5), label, font=font, fill='black')
    for index, (name, box, label) in enumerate([
        ('ref0.png', (251, 263, 405, 361), '正面原画'),
        ('ref1.png', (383, 250, 537, 348), '侧面辅助参考')]):
        y = 31 + index*208
        with Image.open(WORK.parent/name) as ref:
            sheet.paste(ref.crop(box).resize(tile, Image.Resampling.LANCZOS), (0, y))
        draw.text((8, y+180), label, font=font, fill='black')
    source = Path('C:/Users/yuiffy/AppData/Local/Temp/codex-clipboard-8728bb76-2864-48a7-b689-8ed30f7c1a6d.png')
    with Image.open(source) as im:
        sheet.paste(im.crop((137, 486, 419, 665)).resize(tile), (0, 447))
    draw.text((8, 627), '反馈截图 · 实机斜侧面', font=font, fill='black')

    records = {}
    for j, (key, folder) in enumerate([('before', OLD), ('after', WORK)]):
        with np.load(folder/'replay/jog-60-surface.npz') as data:
            frames = data['frames']
            times = data['times']
            rest = frames[np.argmin(abs(times))]
            still = frames[np.argmin(abs(times-3.5))]
            stride = frames[np.argmin(abs(times-2.67))]
            bent = still + .25*(stride-still)
            faces, mats = data['faces'], data['materials']
            skirt = np.unique(faces[mats == 14])
            sk = still[skirt]
            side = abs(sk[:, 0]+.35) > np.quantile(abs(sk[:, 0]+.35), .88)
            records[key] = dict(
                skirt_width_cm=slice_width(still, faces[mats == 14], 98),
                coat_width_cm=slice_width(still, faces[mats == 12], 104),
                side_lower_edge_cm=float(np.quantile(sk[side, 2], .05)),
                peak_stop_offset_cm=max(float(np.linalg.norm(frames[np.argmin(abs(times-t))][skirt]-rest[skirt], axis=1).max()) for t in (3.5, 8.5, 13.5)),
                shorts_pixels={k: [render['view'](pose, faces, mats, angle, 200, 98)[2] for angle in (0, 45, 90, 135, 180, 225, 270, 315)]
                              for k, pose in [('stop', still), ('bent_stance_proxy', bent), ('stride', stride)]})
            for i,(angle,label,pose) in enumerate([(180,'正面',still), (90,'侧面',still),
                    (110,'斜侧面 · 模拟错步站姿',bent)]):
                im = render['picture'](data, pose, angle, 98, textures, uv[data['ids']])
                y = 31+i*208
                sheet.paste(im.crop((28, 65, 312, 246)).resize(tile), (280*(j+1), y))
                draw.text((280*(j+1)+8, y+180), label, font=font, fill='black')
    path = WORK/'reference-comparison.jpg'
    sheet.save(path, quality=94)
    write(WORK/'review.json', dict(measured=records, preview_sha256=sha(path)))
    print(records, flush=True)


if __name__ == '__main__':
    review()
