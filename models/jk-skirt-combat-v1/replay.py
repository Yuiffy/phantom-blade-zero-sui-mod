"""Verify the final mesh on the existing 30/60 Hz motion captures."""
from pathlib import Path
import shutil

from geometry import GAIT, WORK, common, evaluate, read

BLENDER = Path("D:/develop/Blender/blender-4.5.14-windows-x64/blender.exe")


def replay():
    common.W = evaluate.W = WORK
    stage = WORK / "replay"
    stage.mkdir(exist_ok=True)
    shutil.copy2(GAIT / "reference-bones.json", WORK / "reference-bones.json")
    for source in (GAIT / "replay").glob("*.json"):
        if source.name in ("selection.json", "cloth-details.json") or source.stem.split("-")[0] in ("walk", "jog", "crouch"):
            shutil.copy2(source, stage / source.name)
    evaluate.evaluate("replay", WORK / "native/final.json")
    common.run("replay-contacts", [BLENDER, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                                   "-P", common.REPO / "models/jk-skirt-perf-v1/contacts_blender.py", "--", stage])
    for row in read(stage / "contacts.json")["records"]:
        print(row["file"], row["thigh_sum"], row["visible_lining_sum"], flush=True)


if __name__ == "__main__":
    replay()
