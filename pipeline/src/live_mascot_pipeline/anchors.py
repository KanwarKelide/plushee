"""Place 2D feature points (normalised to the subject bbox) onto a mesh.

The front image and the mesh's front projection are assumed to share a bounding box:
u=0 is the subject's left edge as seen by the viewer, v=0 its top. Up is +y.
"""

from __future__ import annotations

import numpy as np
import trimesh

AXES = {
    "+z": np.array([0.0, 0.0, 1.0]),
    "-z": np.array([0.0, 0.0, -1.0]),
    "+x": np.array([1.0, 0.0, 0.0]),
    "-x": np.array([-1.0, 0.0, 0.0]),
}
UP = np.array([0.0, 1.0, 0.0])


def anchors_from_uv(
    mesh: trimesh.Trimesh, points_uv: list[tuple[float, float]], front: str = "+z"
) -> list[tuple[np.ndarray, np.ndarray]]:
    f = AXES[front]
    right = np.cross(UP, f)
    v = mesh.vertices
    pr, pu, pf = v @ right, v @ UP, v @ f
    rmin, rmax, umin, umax = pr.min(), pr.max(), pu.min(), pu.max()
    depth = pf.max() + 1.0
    origins, dirs = [], []
    for u, vv in points_uv:
        x = rmin + u * (rmax - rmin)
        y = umax - vv * (umax - umin)
        origins.append(x * right + y * UP + depth * f)
        dirs.append(-f)
    locs, ray_idx, tri_idx = mesh.ray.intersects_location(
        np.array(origins), np.array(dirs), multiple_hits=False
    )
    out: list[tuple[np.ndarray, np.ndarray] | None] = [None] * len(points_uv)
    for loc, r, t in zip(locs, ray_idx, tri_idx, strict=True):
        normal = np.asarray(mesh.face_normals[int(t)])
        if normal @ f < 0:  # face toward the camera whatever the mesh winding
            normal = -normal
        out[int(r)] = (np.asarray(loc), normal)
    if any(o is None for o in out):
        raise ValueError("ray missed the mesh for at least one point")
    return out  # type: ignore[return-value]
