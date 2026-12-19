"""Fair the circumferential depression at the stocking top."""
import numpy as np
from scipy.interpolate import CubicHermiteSpline, CubicSpline


def contour(points, faces, center, height, angles):
    """Intersect horizontal rays with the outside of one leg."""
    tri = points[faces]
    start = tri
    end = np.roll(tri, 1, axis=1)
    cut = (start[:, :, 2] < height) != (end[:, :, 2] < height)
    start = start[cut].reshape(-1, 2, 3)
    end = end[cut].reshape(-1, 2, 3)
    amount = (height - start[:, :, 2]) / (end[:, :, 2] - start[:, :, 2])
    xy = start[:, :, :2] + amount[:, :, None] * (end[:, :, :2] - start[:, :, :2]) - center
    along = xy[:, 1] - xy[:, 0]
    rays = np.column_stack((np.cos(angles), np.sin(angles)))
    # Find the edge/ray intersection using the perpendicular to each ray.
    perpendicular = np.column_stack((-rays[:, 1], rays[:, 0]))
    with np.errstate(divide="ignore", invalid="ignore"):
        fraction = -(perpendicular @ xy[:, 0].T) / (perpendicular @ along.T)
        distance = rays @ xy[:, 0].T + fraction * (rays @ along.T)
    radius = np.max(np.where((fraction >= 0) & (fraction <= 1), distance, -np.inf), axis=1)
    assert np.isfinite(radius).all() and (radius > 0).all()
    radius[-1] = radius[0]
    return radius


def repair(raw, detail, section, points, faces, smooth):
    """Interpolate between clean cross sections, and rebuild the shading frame."""
    count = len(points)
    lo = section["base_vertex"]
    source = points.astype(float)
    result = source.copy()
    frames = np.frombuffer(raw, "i1", count=8 * count,
                           offset=detail["tangent_span"]["offset"] + 8 * lo).reshape(-1, 8)
    angles = np.linspace(-np.pi, np.pi, 97)
    for sign, center in [(-1, [-11.5, -5.3]), (1, [10.8, -5.3])]:
        center = np.array(center)
        heights = [79., 81., 92., 94.]
        selected = faces[(source[faces, 0] * sign).min(axis=1) > 0]
        rings = np.array([contour(source, selected, center, z, angles) for z in heights])
        rings = CubicSpline(angles, rings, axis=1, bc_type="periodic")
        use = np.flatnonzero((source[:, 0] * sign > 0) & (source[:, 2] > 81) & (source[:, 2] < 92))
        xyz = source[use]
        radial = xyz[:, :2] - center
        theta = np.arctan2(radial[:, 1], radial[:, 0])
        radial /= np.linalg.norm(radial, axis=1, keepdims=True)
        z = xyz[:, 2]
        t = (z - 81) / 11

        def profile(values):
            # All vertices have their own angular sample. Evaluate each
            # corresponding Hermite cubic at its vertex height.
            a, b, c, d = values
            return CubicHermiteSpline([81, 92], np.stack((b, c)),
                                      np.stack(((b-a)/2, (d-c)/2)))

        def evaluate_pair(spline, derivative=0):
            coeff = spline.c[:, 0]
            u = z - 81
            if derivative:
                return (3 * coeff[0] * u + 2 * coeff[1]) * u + coeff[2]
            return ((coeff[0] * u + coeff[1]) * u + coeff[2]) * u + coeff[3]

        height_profile = profile(rings(theta))
        radius = evaluate_pair(height_profile)
        derivative_z = evaluate_pair(height_profile, 1)
        derivative_angle = evaluate_pair(profile(rings(theta, 1)))
        # Blend back to the unedited boot and upper thigh across both boundaries.
        blend = smooth(t * 3.7) * smooth((1-t) * 4)
        fitted = center + radial * radius[:, None]
        result[use, :2] += (fitted - xyz[:, :2]) * blend[:, None]
        around = np.column_stack((-radial[:, 1], radial[:, 0]))
        normal = np.column_stack((radial - around * (derivative_angle / radius)[:, None], -derivative_z))
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        original = frames[use, 4:7] / 127
        normal = original + (normal - original) * blend[:, None]
        normal /= np.linalg.norm(normal, axis=1, keepdims=True)
        tangent = frames[use, :3] / 127
        tangent -= np.sum(tangent * normal, axis=1, keepdims=True) * normal
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        frames[use, :3] = np.rint(127 * tangent).astype("i1")
        frames[use, 4:7] = np.rint(127 * normal).astype("i1")

    return result
