"""Compare the packaged skirt and cuff in matching views and gate installation."""
import runpy
import sys

import numba  # Loaded before the older preview helper named coverage.py.
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from geometry import CODE, PERF, WORK, common, compose, package_verify, decode, read, sha, unpack, write


def normals(label):
    doc = read(WORK / "native" / f"{label}.json")
    positions, _, _, detail = decode(doc)
    packed = np.frombuffer(unpack(doc), "i1", count=8*len(positions),
                           offset=detail["tangent_span"]["offset"]).reshape(-1, 8)
    return packed[:, 4:7].astype(float) / 127


def cuff_preview(data, normal, raster):
    points = data["rest"]
    faces = data["faces"][data["materials"] == 17]
    faces = faces[(points[faces, 2].max(axis=1) > 80) & (points[faces, 2].min(axis=1) < 100)]
    camera = np.array([0, -1, .08])
    camera /= np.linalg.norm(camera)
    down = np.cross([1, 0, 0], camera)
    projected = (points - [0, -6, 88.5]) @ np.array([[1, 0, 0], down, camera]).T
    projected[:, :2] = projected[:, :2] * 8 + 214
    ids, bary = raster(projected, faces, 428)
    valid = ids >= 0
    f = faces[ids[valid]]
    t = bary[valid]
    weights = np.column_stack((1-t.sum(axis=1), t))
    n = (normal[data["ids"][f]] * weights[:, :, None]).sum(axis=1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    z = (points[f, 2] * weights).sum(axis=1)
    skin = np.clip((z-85.65) / .22, 0, 1)[:, None]
    color = [79, 70, 73] + skin * np.array([163, 138, 131])
    light = np.array([.18, -.68, .71])
    rgb = np.full((428, 428, 3), 213, np.uint8)
    rgb[valid] = np.round(color * (.44 + .54 * np.maximum(n @ light, 0)[:, None])).astype(np.uint8)
    region = (z > 86.1) & (z < 88.4) & (n[:, 1] < -.75)
    spread = float(np.percentile(n[region, 2], 95) - np.percentile(n[region, 2], 5))
    return Image.fromarray(rgb).crop((0, 134, 428, 290)), spread


def preview_helpers():
    helper = CODE.parent / "jk-skirt-rear-v1"
    sys.path.insert(0, str(helper))
    saved_work = [module.W for module in (common, compose, package_verify)]
    common.W = PERF.parent / "jk-skirt-perf-v1"
    try:
        render = runpy.run_path(str(helper / "coverage.py"))
    finally:
        common.W, compose.W, package_verify.W = saved_work
        sys.path.remove(str(helper))
    source = PERF.parent / "outfit-patterns-v1"
    textures = []
    for row in read(source / "preview-materials.json")["jk"]:
        path = source / "jk-after.png" if row["package"].endswith("/T_JK_Base") else row["path"]
        with Image.open(path) as image:
            textures.append(np.array(image.convert("RGB").resize((2048, 2048))))
    return render, textures


def review():
    render, textures = preview_helpers()
    canvas = Image.new("RGB", (856, 652), "white")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
    spreads = {}
    for col, (version, label, name) in enumerate((("before", "before", "修前"), ("after", "final", "修后"))):
        x = col * 428
        with np.load(WORK / f"{version}-poses.npz") as data:
            for row, (pose, angle, height, title) in enumerate((
                    ("wide", 0, 95, "宽站姿 · 后视"),
                    ("step-left", -78, 96, "交错抬腿 · 侧视"))):
                frame = data["frames"][list(data["poses"]).index(pose)]
                panel = render["picture"](data, frame, angle, height, textures, data["uv"])
                canvas.paste(panel.crop((16, 79, 324, 232)).resize((428, 212)), (x, row*234+25))
                draw.text((x+9, row*234+2), f"{name}　{title}", font=font, fill="black")
            panel, spreads[version] = cuff_preview(data, normals(label), render["raster"])
            canvas.paste(panel, (x, 493))
            draw.text((x+9, 470), f"{name}　袜口法线对照", font=font, fill="black")
    canvas.save(WORK / "comparison.jpg", quality=94)
    contacts = read(WORK / "combat-contacts.json")
    assert len(contacts["after"]) == 29
    assert all(not items["thigh"] for items in contacts["after"].values())
    comparison = {pose: {version: len(data[pose]["thigh"]) for version, data in contacts.items()}
                  for pose in ("wide", "crouch", "step-left", "step-right")}
    assert comparison["wide"]["pink-beret"] == 0 and comparison["wide"]["before"] > 0
    assert comparison["crouch"]["pink-beret"] > 0 and comparison["crouch"]["before"] == 0
    assert spreads["after"] < .6 * spreads["before"], spreads
    legacy = read(WORK / "replay/evaluation.json")
    assert legacy["passed"] and legacy["document_sha256"] == sha(WORK / "native/final.json")
    replay = read(WORK / "replay/contacts.json")["records"]
    assert len(replay) == 6 and all(row["thigh_sum"] == row["visible_lining_sum"] == 0 for row in replay)
    artifacts = ("comparison.jpg", "combat-contacts.json", "replay/evaluation.json", "replay/contacts.json")
    write(WORK / "review.json", dict(passed=True, samples=len(contacts["after"]),
          body_sha256=read(WORK / "build.json")["body_sha256"], cuff_normal_z_spread=spreads,
          thigh_edges_crossing=comparison,
          replay_peak_walk_lift_cm=max(row["peak_up95_cm"] for row in legacy["records"] if row["profile"] == "walk"),
          hashes={name: sha(WORK / name) for name in artifacts}))
    print(spreads, flush=True)


if __name__ == "__main__":
    review()
