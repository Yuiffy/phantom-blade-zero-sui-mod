"""Inspect the mounted mesh in natural and wide standing poses."""
import runpy

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from geometry import CODE, SKIRT, STOCKINGS, decode, read, sha, unpack, write
from pose_probe import reconstruct
from replay import BLENDER
from restore_beret import WORK, common, configure


def main():
    configure()
    material_map = {mat: mat for mat in (0, 8, 9, 12, 13, SKIRT, 15, 16, STOCKINGS)}
    for version in ("before", "final"):
        doc = read(WORK / "native" / f"{version}.json")
        probes = reconstruct(decode(doc), unpack(doc), material_map)
        np.savez_compressed(WORK / f"{version}-poses.npz", **probes)
    common.run("standing-contacts", [BLENDER, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
               "-P", CODE / "check_contacts.py", "--", WORK, "before", "final"])
    measurements = read(WORK / "combat-contacts.json")
    contacts = {name: len(row["thigh"]) for name, row in measurements["final"].items()}
    render, textures = runpy.run_path(str(CODE / "review.py"))["preview_helpers"]()
    canvas = Image.new("RGB", (840, 660), "white")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
    for column, (version, label) in enumerate([("before", "上一版 JK"), ("final", "移植小粉帽旧裙型后")]):
        x = column * 420
        with np.load(WORK / f"{version}-poses.npz") as mesh:
            for row, (pose, angle, title) in enumerate([
                ("rest", 145, "自然站姿 · 正侧面"),
                ("rest", -53, "自然站姿 · 后侧面"),
                ("wide", 0, "宽站姿 · 后视"),
            ]):
                frame = mesh["frames"][list(mesh["poses"]).index(pose)]
                panel = render["picture"](mesh, frame, angle, 97, textures, mesh["uv"])
                canvas.paste(panel.crop((11, 77, 329, 224)).resize((420, 194)), (x, row * 220 + 25))
                draw.text((x + 8, row * 220 + 2), f"{label}　{title}", font=font, fill="black")
    image = WORK / "comparison.jpg"
    canvas.save(image, quality=95)
    print(contacts, flush=True)
    standing = [pose for pose in contacts if pose == "rest" or pose.startswith("wide")]
    assert len(standing) == 13 and all(contacts[pose] == 0 for pose in standing), contacts
    write(WORK / "review.json", dict(passed=True, thigh_edges_crossing=contacts,
          body_sha256=read(WORK / "build.json")["body_sha256"], comparison_sha256=sha(image)))


if __name__ == "__main__":
    main()
