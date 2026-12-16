"""EyeAnchors stage: place the face on a contract-space mesh (front +z).

Mouth and cheeks follow the runtime placeholder's proportions (placeholder.ts, height 2):
mouth 1.0 eye radius below the eye centres, cheeks 1.4 eye radii outward at mouth height.
"""

from __future__ import annotations

import numpy as np
import trimesh

from .anchors import anchors_from_uv
from .contract import Anchor, EyeAnchor
from .eyes import Eye

MOUTH_DROP_R = 1.0
CHEEK_OUT_R = 1.4


def _t(a) -> tuple[float, float, float]:
    return tuple(float(x) for x in a)  # type: ignore[return-value]


def _unit(n) -> tuple[float, float, float]:
    n = np.asarray(n, float)
    return _t(n / max(float(np.linalg.norm(n)), 1e-9))


def _surface_normal(mesh: trimesh.Trimesh, point, radius: float) -> tuple[float, float, float]:
    """Area-weighted mean face normal over a disc around point, facing +z.

    The single hit triangle is not enough: residual dents and small bumps under a feature
    tilt it, and the runtime turns each face part to its anchor normal.
    """
    centres = mesh.triangles_center
    dist = np.linalg.norm(centres - np.asarray(point), axis=1)
    near = dist < radius
    if not near.any():
        near = np.arange(len(centres)) == np.argmin(dist)
    n = (mesh.face_normals[near] * mesh.area_faces[near][:, None]).sum(axis=0)
    if n[2] < 0:  # winding-independent: the face looks toward the camera
        n = -n
    return _unit(n)


def face_anchors(
    mesh: trimesh.Trimesh, eyes: list[Eye], bbox: tuple[int, int, int, int]
) -> tuple[list[EyeAnchor], Anchor, list[Anchor] | None]:
    _, _, w, h = bbox
    left, right = sorted(eyes, key=lambda e: e.u)
    width = float(np.ptp(mesh.vertices[:, 0]))
    hits = anchors_from_uv(mesh, [(left.u, left.v), (right.u, right.v)], front="+z")
    # Mascots are symmetric and the runtime sizes mouth and cheeks from eyes[0].radius, so both
    # eyes get the mean radius.
    r_u = (left.radius + right.radius) / 2  # normalised to bbox width
    radius = r_u * width
    span = 1.5 * radius  # disc for the surface normals
    eye_anchors = [
        EyeAnchor(pos=_t(p), normal=_surface_normal(mesh, p, span), radius=radius)
        for p, _ in hits
    ]
    mouth_v = (left.v + right.v) / 2 + MOUTH_DROP_R * r_u * w / h
    (mp, _), = anchors_from_uv(mesh, [((left.u + right.u) / 2, mouth_v)], front="+z")
    mouth = Anchor(pos=_t(mp), normal=_surface_normal(mesh, mp, span))
    try:
        ch = anchors_from_uv(
            mesh,
            [(left.u - CHEEK_OUT_R * r_u, mouth_v), (right.u + CHEEK_OUT_R * r_u, mouth_v)],
            front="+z",
        )
        cheeks: list[Anchor] | None = [
            Anchor(pos=_t(p), normal=_surface_normal(mesh, p, span)) for p, _ in ch
        ]
    except ValueError:
        cheeks = None
    return eye_anchors, mouth, cheeks
