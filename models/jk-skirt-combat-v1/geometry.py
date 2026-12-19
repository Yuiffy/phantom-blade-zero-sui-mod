"""Refit the JK rear and side pleats on the effective Gait1 body."""
from pathlib import Path
import sys

import numpy as np

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE.parent / "jk-skirt-gait"))
from garment import WORK as GAIT, PERF, common, compose, package_verify, evaluate
from garment import decode, unpack, read, write, sha, smooth
from garment import previous
from stocking import repair

WORK = common.REPO / "private/jk-skirt-combat-v1"
BONES = read(PERF / "reference-bones.json")
NAMES = [bone["name"] for bone in BONES]
SKIRT = 14
STOCKINGS = 17


def vertices(section):
    start = section["base_vertex"]
    return slice(start, start + section["vertices"])


def rear_side(points):
    x, y, z = points.T
    side = smooth((abs(x + .35) - 4) / 8)
    rear = smooth((4 - y) / 11)
    free = smooth((111 - z) / 15)
    return side * rear * free


def skirt_shape(points, width=1.4, depth=1.4, front=.85, tuck=.65):
    x, y, z = points.T
    alpha = rear_side(points)
    offset = np.column_stack((width * np.tanh((x + .35) / 7),
                              -depth * smooth((2 - y) / 12), np.zeros(len(x))))
    result = points + offset * alpha[:, None]
    front_mask = smooth((y + 1) / 6)
    result[:, 1] += front * front_mask * smooth((110 - z) / 7) * smooth((z - 91) / 8)
    result[:, 1] -= tuck * front_mask * smooth((97 - z) / 7)
    return result


def skirt_skin(points, skin, local, strength=.55, front=.35):
    side = smooth((points[:, 0] + 4.35) / 8)
    target = np.zeros_like(skin)
    target[:, local.index("thigh_l")] = side
    target[:, local.index("thigh_r")] = 1 - side
    x, y, z = points.T
    front_side = (smooth((abs(x + .35) - 4) / 7) * smooth((y + 2) / 7)
                  * smooth((110 - z) / 7) * smooth((z - 95) / 6))
    blend = np.maximum(strength * rear_side(points), front * front_side)
    return skin + (target - skin) * blend[:, None]


def thigh_shape(points, amount=1.05):
    """Ease the front thigh under the pleat when the knee comes up."""
    _, y, z = points.T
    result = points.copy()
    result[:, 1] -= amount * smooth((y+.8)/3.2) * smooth((z-86)/4) * smooth((100-z)/5)
    return result


def patch(document):
    positions, weights, indices, detail = decode(document)
    section = detail["sections"][SKIRT]
    assert section["material"] == SKIRT and section["cloth_index"] == 2
    assert all(row[3] == 65535 for row in section["cloth_maps"][0]["source"])
    vertex_range = vertices(section)
    points = positions[vertex_range].astype(float)
    native = bytearray(unpack(document))
    previous.reshape(native, detail, section, points, skirt_shape)

    local = [NAMES[i] for i in section["bone_map"]]
    assert set(local) == {"pelvis", "thigh_l", "thigh_r"}
    old = np.array([[row.get(name, 0) for name in local] for row in weights[vertex_range]])
    new = skirt_skin(points, old, local)
    slots = detail["max_influences"]
    assert not detail["bone_indices_16_bit"] and not detail["bone_weights_16_bit"]
    packed = np.frombuffer(native, "u1", count=2 * slots * len(points),
                           offset=detail["weight_span"]["offset"] + 2 * slots * vertex_range.start)
    packed = packed.reshape(-1, 2 * slots)
    changed = np.where(np.any(abs(new - old) > 1e-8, axis=1))[0]
    order = np.argsort(-new[changed], axis=1)
    ints = np.round(np.take_along_axis(new[changed], order, axis=1) * 255).astype(int)
    ints[:, 0] += 255 - ints.sum(axis=1)
    assert ints.min() >= 0
    packed[changed] = 0
    packed[changed, :3] = order
    packed[changed, slots:slots+3] = ints

    leg = detail["sections"][STOCKINGS]
    assert leg["material"] == STOCKINGS and leg["cloth_index"] == -1
    start = leg["base_index"]
    vertex_range = vertices(leg)
    faces = indices[start:start + 3 * leg["triangles"]].reshape(-1, 3) - vertex_range.start
    cuff = repair(native, detail, leg, positions[vertex_range], faces, smooth)
    previous.reshape(native, detail, leg, cuff, thigh_shape)
    return bytes(native)
