"""Restore the mounted Pink Beret skirt and lining on the JK body."""
from datetime import datetime
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np

from geometry import WORK as COMBAT, common, compose, package_verify, decode, unpack, read, write, sha, smooth
from geometry import previous, vertices
from package import BODY, NAME as REJECTED, payloads
from stocking import repair

WORK = COMBAT.parent / "jk-skirt-beret-fit"
NAME = "zzzzzzzzzzzzzzzzzzz_Sui_JKBeretSkirt1_22_P"
BERET = common.relative_package("/HuaShira/Mods/SuiPBZ/PinkBeret/PinkBeret_GuYou") + ".uasset"
TRIPLET = (".pak", ".ucas", ".utoc")


def configure():
    WORK.mkdir(exist_ok=True)
    common.W = compose.W = package_verify.W = WORK


def standing_clearance(points):
    x, y, z = points.T
    result = points.copy()
    # Ease the upper front thigh under the existing side pleat in an offset stance.
    result[:, 1] -= .7 * smooth((-x - 5) / 4) * smooth((y - .4) / 1.9) * smooth((z - 97) / 4)
    return result


def transplant(jk_doc, beret_doc):
    sys.path.insert(0, str(WORK.parent / "jk-pink-beret-v8"))
    import patch_face as beret

    _, _, jk_i, jk_layout = decode(jk_doc)
    beret_p, _, beret_i, beret_layout = beret.decode(beret_doc)
    raw = bytearray(unpack(jk_doc))
    source = beret.native(beret_doc)
    slots = jk_layout["max_influences"]
    assert slots == beret_layout["max_influences"] == 8
    for layout in (jk_layout, beret_layout):
        assert not layout["bone_indices_16_bit"] and not layout["bone_weights_16_bit"]
        assert layout["reference_bones"] == 264
    for destination, source_slot in [(8, "MI_JK_SafetyLining"), (14, "MI_JK_PleatedSkirt"), (17, "MI_JK_Stockings")]:
        jk = jk_layout["sections"][destination]
        pink = next(s for s in beret_layout["sections"] if beret.slot_names[s["material"]] == source_slot)
        lo, src = jk["base_vertex"], pink["base_vertex"]
        run = jk["vertices"]
        assert run == pink["vertices"] and jk["triangles"] == pink["triangles"]
        assert jk["bone_map"] == pink["bone_map"]
        jk_tris = jk_i[jk["base_index"]:jk["base_index"] + 3 * jk["triangles"]] - lo
        source_tris = beret_i[pink["base_index"]:pink["base_index"] + 3 * pink["triangles"]] - src
        assert np.array_equal(jk_tris, source_tris)
        assert pink["cloth_index"] == -1
        for span, stride in (("position_span", 12), ("tangent_span", 8), ("uv_span", 4), ("weight_span", slots * 2)):
            a = jk_layout[span]["offset"] + lo * stride
            b = beret_layout[span]["offset"] + src * stride
            raw[a:a + run * stride] = source[b:b + run * stride]
        if destination == 14:
            assert all(row[3] == 65535 for row in jk["cloth_maps"][0]["source"])
        if destination == 17:
            # Keep the smooth transition from sock to skin on the old leg shape.
            cuff = repair(raw, jk_layout, jk, beret_p[vertices(pink)], jk_tris.reshape(-1, 3), smooth)
            previous.reshape(raw, jk_layout, jk, cuff, standing_clearance)
    return bytes(raw)


def verify(label, mounts):
    report = read(WORK / "build.json")
    resolved = compose.extract(label, mounts)
    body = resolved / BODY
    assert sha(body.with_suffix(".uexp")) == report["body_sha256"]
    doc = compose.tojson(label, body)
    before = read(WORK / "native/before.json")
    pink = read(WORK / "native/pink-beret.json")
    assert before["Imports"] == doc["Imports"] and before["NameMap"] == doc["NameMap"]
    assert unpack(doc) == transplant(before, pink)
    retained = payloads(resolved)
    retained.pop(BODY.replace(".uasset", ".uexp"))
    assert retained == read(WORK / "retained-payloads.json")
    if label == "final":
        package_verify.cue("before", [common.MODS])
    original_metadata = {
        p: read(WORK / "independent/before" / (common.relative_package(p) + ".json"))
        for p in (common.BODY, common.PA)
    }
    assert package_verify.cue(label, mounts) == original_metadata
    write(WORK / f"{label}-verification.json", dict(passed=True, retained_payloads=len(retained),
          body_sha256=report["body_sha256"]))


def build():
    before = common.snapshot()
    rejected = read(COMBAT / "installation.json")["added"]
    assert all(row in before for row in rejected)
    legacy = compose.extract("before", [common.MODS])
    body, beret = legacy / BODY, legacy / BERET
    jk_doc = compose.tojson("before", body)
    pink_doc = compose.tojson("pink-beret", beret)
    payload = body.with_suffix(".uexp").read_bytes()
    original = unpack(jk_doc)
    assert payload.count(original) == 1
    replaced = transplant(jk_doc, pink_doc)
    assert len(replaced) == len(original)
    target = WORK / "legacy" / BODY
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(body, target)
    target.with_suffix(".uexp").write_bytes(payload.replace(original, replaced, 1))
    container = WORK / "container"
    container.mkdir(exist_ok=True)
    utoc = container / f"{NAME}.utoc"
    retoc = common.diag.TOOLS / "retoc.exe"
    common.run("pack", [retoc, "to-zen", "--version", "UE5_6", "--no-parallel", WORK / "legacy", utoc])
    listing = common.run("list", [retoc, "list", "--path", utoc])
    names = [line.split()[-1].replace(chr(92), "/").removeprefix("../../../")
             for line in listing.splitlines() if line.strip().endswith(".uasset")]
    assert names == [BODY]
    files = [dict(name=NAME + ext, sha256=sha(container / (NAME + ext)),
                  bytes=(container / (NAME + ext)).stat().st_size) for ext in TRIPLET]
    retained = payloads(legacy)
    retained.pop(BODY.replace(".uasset", ".uexp"))
    write(WORK / "retained-payloads.json", retained)
    write(WORK / "build.json", dict(before=before, files=files, body_sha256=sha(target.with_suffix(".uexp"))))
    verify("final", [common.MODS, container])
    print("Restored Pink Beret skirt packaged and verified", flush=True)


def install():
    report = read(WORK / "build.json")
    review = read(WORK / "review.json")
    assert review["passed"] and review["body_sha256"] == report["body_sha256"]
    assert sha(WORK / "comparison.jpg") == review["comparison_sha256"]
    assert read(WORK / "final-verification.json")["passed"]
    before = common.snapshot()
    assert before == report["before"] and not common.game_pids()
    rejected = {REJECTED + ext for ext in TRIPLET}
    old_files = [row for row in before if row["name"] in rejected]
    assert len(old_files) == len(TRIPLET)
    staged_paths, placed = [], []
    with tempfile.TemporaryDirectory(dir=common.MODS.parent) as stage:
        stage = Path(stage)
        for row in report["files"]:
            path = stage / row["name"]
            shutil.copyfile(WORK / "container" / path.name, path)
            assert sha(path) == row["sha256"]
            staged_paths.append(path)
        backup = common.MODS.parent / ("SuiJK-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        backup.mkdir()
        moved = []
        try:
            for path in staged_paths:
                assert not common.game_pids()
                dest = common.MODS / path.name
                path.rename(dest)
                placed.append(dest)
            for row in reversed(old_files):
                assert not common.game_pids()
                path = common.MODS / row["name"]
                assert sha(path) == row["sha256"]
                path.rename(backup / path.name)
                moved.append(path)
            verify("installed", [common.MODS])
            after = common.snapshot()
            expected = {row["name"]: row for row in before + report["files"] if row["name"] not in rejected}
            assert len(after) == len(expected) and all(expected.get(row["name"]) == row for row in after)
        except BaseException:
            if not common.game_pids():
                for path in reversed(moved):
                    (backup / path.name).rename(path)
                for path in reversed(placed):
                    path.rename(stage / path.name)
            raise
    write(WORK / "installation.json", dict(installed_at=datetime.now().astimezone().isoformat(),
          backup=str(backup), before=before, after=after, added=report["files"], removed=old_files,
          game_runtime_tested=False))
    print("Installed the restored skirt and backed up the rejected revision", flush=True)


if __name__ == "__main__":
    configure()
    install() if sys.argv[1:] == ["install"] else build()
