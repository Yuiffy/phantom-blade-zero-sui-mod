"""Build and install the body-only JK combat fit for PBZ build 26367565."""
from datetime import datetime
from pathlib import Path
import shutil
import sys
import tempfile

import numpy as np

from geometry import GAIT, WORK, SKIRT, STOCKINGS, common, compose, package_verify
from geometry import decode, patch, read, sha, unpack, vertices, write

NAME = "zzzzzzzzzzzzzzzzzz_Sui_JKSkirtCombat1_21_P"
BODY = common.relative_package(common.BODY) + ".uasset"
CONTAINER = WORK / "container"


def configure():
    WORK.mkdir(exist_ok=True)
    common.W = compose.W = package_verify.W = WORK


def payloads(legacy):
    return {p.relative_to(legacy).as_posix(): sha(p) for ext in ("*.uexp", "*.ubulk", "*.uptnl")
            for p in legacy.rglob(ext)}


def verify(label, dirs):
    before = read(WORK / "native/before.json")
    resolved = compose.extract(label, dirs)
    body = resolved / BODY
    doc = compose.tojson(label, body)
    assert doc["Imports"] == before["Imports"] and doc["NameMap"] == before["NameMap"]
    assert sha(body.with_suffix(".uexp")) == read(WORK / "build.json")["body_sha256"]
    old_raw, new_raw = unpack(before), unpack(doc)
    assert new_raw == patch(before)
    previous, weights_before, indices_before, details = decode(before)
    current, weights_after, indices_after, actual = decode(doc)
    skirt, leg = (vertices(details["sections"][section]) for section in (SKIRT, STOCKINGS))
    assert np.array_equal(indices_before, indices_after) and details["sections"] == actual["sections"]
    assert weights_before[:skirt.start] == weights_after[:skirt.start]
    assert weights_before[skirt.stop:] == weights_after[skirt.stop:]
    allowed = np.zeros(len(previous), bool)
    allowed[skirt] = True
    allowed[leg] = (previous[leg, 2] > 81) & (previous[leg, 2] < 100)
    changed = np.any(previous != current, axis=1)
    assert not np.any(changed & ~allowed)
    assert details["reference_bones"] == actual["reference_bones"] and actual["weights_normalized_exactly"]
    tangent_offset = details["tangent_span"]["offset"]
    old_tangents = np.frombuffer(old_raw, "i1", count=len(current) * 8, offset=tangent_offset).reshape(-1, 8)
    new_tangents = np.frombuffer(new_raw, "i1", count=len(current) * 8, offset=tangent_offset).reshape(-1, 8)
    old_sign, tangent_sign = old_tangents[:, [3, 7]], new_tangents[:, [3, 7]]
    assert np.array_equal(tangent_sign, old_sign)
    assert np.array_equal(old_tangents[~allowed], new_tangents[~allowed])
    for field in ("uv_span", "index_span", "gpu_cloth_mapping_span"):
        start = details[field]["offset"]
        end = start + details[field]["bytes"]
        assert old_raw[start:end] == new_raw[start:end]

    baseline = read(WORK / "retained-payloads.json")
    other = payloads(resolved)
    other.pop(BODY.replace(".uasset", ".uexp"))
    assert other == baseline
    independent = package_verify.cue(label, dirs)
    assert independent == {p: read(GAIT / "independent/installed" / (common.relative_package(p) + ".json"))
                           for p in independent}
    report = dict(passed=True, body_sha256=sha(body.with_suffix(".uexp")),
                  retained_payloads=len(other), changed_skirt_positions=int(changed[skirt].sum()),
                  changed_stocking_positions=int(changed[leg].sum()),
                  max_skirt_displacement_cm=float(np.linalg.norm(current[skirt]-previous[skirt], axis=1).max()),
                  max_stocking_displacement_cm=float(np.linalg.norm(current[leg]-previous[leg], axis=1).max()))
    write(WORK / f"{label}-verification.json", report)
    print(label, report, flush=True)


def build():
    before = common.snapshot()
    source = compose.extract("before", [common.MODS]) / BODY
    assert sha(source.with_suffix(".uexp")) == read(GAIT / "build.json")["payload"]
    doc = compose.tojson("before", source)
    old = unpack(doc)
    payload = source.with_suffix(".uexp").read_bytes()
    assert payload.count(old) == 1
    patched = patch(doc)
    assert len(patched) == len(old)
    destination = WORK / "legacy" / BODY
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    destination.with_suffix(".uexp").write_bytes(payload.replace(old, patched, 1))
    CONTAINER.mkdir(exist_ok=True)
    retoc = common.diag.TOOLS / "retoc.exe"
    utoc = CONTAINER / f"{NAME}.utoc"
    common.run("pack", [retoc, "to-zen", "--version", "UE5_6", "--no-parallel", WORK / "legacy", utoc])
    listing = common.run("list", [retoc, "list", "--path", utoc])
    packages = [line.split()[-1].replace(chr(92), "/").removeprefix("../../../")
                for line in listing.splitlines() if line.strip().endswith(".uasset")]
    assert packages == [BODY]
    files = [dict(name=p.name, bytes=p.stat().st_size, sha256=sha(p)) for p in sorted(CONTAINER.iterdir())]
    assert {row["name"] for row in files} == {NAME + ext for ext in (".pak", ".ucas", ".utoc")}
    retained = payloads(WORK / "before-legacy")
    retained.pop(BODY.replace(".uasset", ".uexp"))
    write(WORK / "retained-payloads.json", retained)
    write(WORK / "build.json", dict(before=before, files=files, packages=packages,
                                   body_sha256=sha(destination.with_suffix(".uexp"))))
    verify("final", [common.MODS, CONTAINER])


def install():
    build = read(WORK / "build.json")
    review = read(WORK / "review.json")
    assert read(WORK / "final-verification.json")["passed"]
    assert review["passed"] and all(sha(WORK / name) == digest for name, digest in review["hashes"].items())
    assert build["body_sha256"] == review["body_sha256"]
    before = common.snapshot()
    assert before == build["before"] and not common.game_pids()
    placed = []
    try:
        with tempfile.TemporaryDirectory(dir=common.MODS.parent) as stage:
            for row in sorted(build["files"], key=lambda r: r["name"].endswith(".utoc")):
                staged = Path(stage) / row["name"]
                shutil.copyfile(CONTAINER / staged.name, staged)
                assert sha(staged) == row["sha256"] and not common.game_pids()
                destination = common.MODS / staged.name
                staged.rename(destination)
                placed.append((destination, row["sha256"]))
        verify("installed", [common.MODS])
        after = common.snapshot()
        expected = {row["name"]: row for row in before + build["files"]}
        assert len(after) == len(expected) and all(expected.get(row["name"]) == row for row in after)
    except BaseException:
        if not common.game_pids():
            for path, digest in reversed(placed):
                if path.is_file() and sha(path) == digest:
                    path.unlink()
        raise
    write(WORK / "installation.json", dict(installed_at=datetime.now().astimezone().isoformat(),
          before=before, after=after, added=build["files"], game_runtime_tested=False))


if __name__ == "__main__":
    configure()
    install() if sys.argv[1:] == ["install"] else build()
