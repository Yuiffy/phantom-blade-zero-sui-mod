"""Articulate the reference skeleton and export before/after render probes."""
import numpy as np
from scipy.spatial.transform import Rotation

from geometry import WORK, BONES, NAMES, SKIRT, STOCKINGS, common, compose
from geometry import decode, evaluate, read, unpack, vertices

# Component-space hip and knee rotations, in degrees. Positive X flexes the
# thigh toward +Y. Outward abduction uses opposite Y rotations per side.
POSES = {
    "rest": (0, 0, 0, 0, 0, 0),
    "wide": (12, 6, 22, 25, 18, 15),
    "wide-left": (24, -5, 21, 24, 28, 10),
    "wide-right": (-5, 24, 24, 21, 10, 28),
    "deep-wide": (37, 33, 31, 29, 55, 52),
    "crouch": (54, 54, 10, 11, 90, 90),
    "step-left": (70, 4, 16, 15, 92, 15),
    "step-right": (4, 70, 15, 16, 15, 92),
}


def transforms(angles):
    left, right, spread_left, spread_right, knee_left, knee_right = angles
    rotations = {
        "thigh_l": (left, -spread_left, 0), "thigh_r": (right, spread_right, 0),
        "calf_l": (-knee_left, 0, 0), "calf_r": (-knee_right, 0, 0),
    }
    ref = evaluate.matrices(BONES)
    world = []
    for j, bone in enumerate(BONES):
        parent = bone["parent"]
        rest_local = np.linalg.solve(ref[parent], ref[j]) if parent >= 0 else ref[j].copy()
        name = bone["name"]
        if name in rotations:
            # Express the axis in the parent reference frame before applying it.
            axes = ref[parent, :3, :3]
            delta = Rotation.from_euler("yxz", np.array(rotations[name])[[1, 0, 2]], degrees=True).as_matrix()
            rest_local[:3, :3] = axes.T @ delta @ axes @ rest_local[:3, :3]
        world.append(world[parent] @ rest_local if parent >= 0 else rest_local)
    return np.array(world) @ np.linalg.inv(ref)


def sampling_poses():
    result = {}
    for name, angles in POSES.items():
        steps = [1] if name == "rest" else [.25, .5, .75, 1]
        for weight in steps:
            key = name if weight == 1 else f"{name}-{int(100 * weight)}"
            result[key] = transforms(np.array(angles) * weight)
    return result


def reconstruct(mesh, native, material_map):
    positions, weights, indices, details = mesh
    uv = np.frombuffer(native, "<f2", count=2 * len(positions),
                       offset=details["uv_span"]["offset"]).astype("f4").reshape(-1, 2)
    selected = [s for s in details["sections"] if s["material"] in material_map and not s["disabled"]]
    # The full topology is kept in the preview to account for occlusion.
    ids = np.concatenate([np.arange(vertices(s).start, vertices(s).stop) for s in selected])
    remap = np.full(len(positions), -1)
    remap[ids] = np.arange(len(ids))
    points = positions[ids]
    faces = np.concatenate([remap[indices[s["base_index"]:s["base_index"]+3*s["triangles"]]].reshape(-1, 3)
                            for s in selected])
    materials = np.repeat([material_map[s["material"]] for s in selected], [s["triangles"] for s in selected])
    influences = {}
    for j, native_id in enumerate(ids):
        for name, amount in weights[native_id].items():
            influences.setdefault(NAMES.index(name), []).append((j, amount))
    frames = []
    poses = sampling_poses()
    for transform in poses.values():
        frame = np.zeros_like(points)
        for bone, entries in influences.items():
            ix, weight = np.array(entries).T
            ix = ix.astype(int)
            frame[ix] += (points[ix] @ transform[bone, :3, :3].T + transform[bone, :3, 3]) * weight[:, None]
        frames.append(frame)
    return dict(ids=ids, rest=points, uv=uv[ids], faces=faces, materials=materials, frames=frames, poses=list(poses))


def beret_probe():
    import sys
    sys.path.insert(0, str(WORK.parent / "jk-pink-beret-v8"))
    import patch_face as beret
    common.W = compose.W = WORK
    package = common.relative_package("/HuaShira/Mods/SuiPBZ/PinkBeret/PinkBeret_GuYou")
    doc = compose.tojson("pink-beret", WORK / "before-legacy" / f"{package}.uasset")
    material_map = {
        beret.slot_names.index(name): mat for name, mat in [
            ("MI_JK_PleatedSkirt", SKIRT), ("MI_JK_Stockings", STOCKINGS),
            ("MI_JK_SafetyLining", 8), ("MI_JK_PinkBeret", 12),
        ]
    }
    return reconstruct(beret.decode(doc), beret.native(doc), material_map)


if __name__ == "__main__":
    material_map = {mat: mat for mat in (0, 8, 9, 12, 13, SKIRT, 15, 16, STOCKINGS)}
    for version, label in (("before", "before"), ("after", "final")):
        doc = read(WORK / "native" / f"{label}.json")
        np.savez_compressed(WORK / f"{version}-poses.npz", **reconstruct(decode(doc), unpack(doc), material_map))
    np.savez_compressed(WORK / "pink-beret-poses.npz", **beret_probe())
