"""Count thigh/lining edges crossing the visible skirt in the combat probes."""
import json
from pathlib import Path
import sys

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np


def intersections(points, tree, edges):
    hits = []
    for a, b in edges:
        delta = points[b] - points[a]
        length = delta.length
        if length > .03:
            hit, _, _, distance = tree.ray_cast(points[a], delta / length, length)
            if hit is not None and .015 < distance < length - .015:
                hits.append((int(a), int(b), list(hit)))
    return hits


def measure(data):
    faces, materials, rest = (data[k] for k in ("faces", "materials", "rest"))
    skirt = faces[materials == 14].tolist()
    edges = {}
    for name, mat in (("thigh", 17), ("lining", 8), ("cardigan", 12)):
        tri = faces[materials == mat]
        pairs = np.sort(np.stack((tri, np.roll(tri, 1, axis=1)), axis=-1).reshape(-1, 2), axis=1)
        height = rest[pairs, 2]
        edges[name] = np.unique(pairs[(height.min(axis=1) > 77) & (height.max(axis=1) < 117)], axis=0)
    result = {}
    for name, frame in zip(data["poses"], data["frames"]):
        points = [Vector(p) for p in frame]
        tree = BVHTree.FromPolygons(points, skirt, all_triangles=True)
        result[str(name)] = {label: intersections(points, tree, pairs) for label, pairs in edges.items()}
    return result


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    work = Path(args[0])
    versions = args[1:] or ["pink-beret", "before", "after"]
    reports = {}
    for version in versions:
        with np.load(work / f"{version}-poses.npz") as data:
            reports[version] = measure(data)
    (work / "combat-contacts.json").write_text(json.dumps(reports))
    for name, row in reports[versions[0]].items():
        print(name, {part: tuple(len(reports[v][name][part]) for v in versions)
                     for part in row})
