"""RegionAndUV stage, on a mesh already in contract space (y up, front +z, feet at y = 0)."""

from __future__ import annotations

import cv2
import numpy as np
import trimesh
from scipy import ndimage


def _drop_rim(
    labels: np.ndarray, bbox: tuple[int, int, int, int], both: bool = False
) -> np.ndarray:
    """Relabel the lit outline: a colour-b pixel in a band along the alpha edge takes the label
    just inside the band when that is colour a. Cream that continues inward stays cream.
    A colour-b part narrower than about two bands (~10 px at 1024 px: a thin beak tip or foot
    seen edge-on) has no core of its own, so it is relabelled a as a whole. Accepted for v1.
    With `both`, a colour-a rim on a colour-b part is relabelled too (the side of a hat)."""
    subject = labels >= 0
    band = max(4, int(np.ceil(0.015 * bbox[2])))
    core = ndimage.binary_erosion(subject, iterations=band)
    if not core.any():
        return labels
    near = ndimage.distance_transform_edt(~core, return_distances=False, return_indices=True)
    inward = labels[near[0], near[1]]
    out = labels.copy()
    out[(labels == 1) & ~core & (inward == 0)] = 0
    if both:
        out[(labels == 0) & ~core & (inward == 1)] = 1
    return out


def _drop_specks(labels: np.ndarray, bbox: tuple[int, int, int, int]) -> np.ndarray:
    """Smooth away lines under ~2% of the subject's width, then relabel small patches.

    Blush and crease shading on a pale face otherwise reads as flecks of the other colour. The
    limit is 0.4% of the subject's box, or 1.5% for body colour fully inside colour b (a brow).
    A patch on the outline is a real part: a gingerbread hand beyond its icing cuff.
    """
    near = ndimage.distance_transform_edt(labels < 0, return_distances=False, return_indices=True)
    k = max(3, int(0.04 * bbox[2]) | 1)
    smooth = cv2.medianBlur(labels[near[0], near[1]].astype(np.uint8), k)
    out = np.where(labels >= 0, smooth, labels).astype(labels.dtype)
    box = bbox[2] * bbox[3]
    # Reach past the lit fringe (see _drop_rim), which can ring a hand in colour b.
    reach = 2 * max(4, int(np.ceil(0.03 * bbox[2]))) + 1
    rim = cv2.dilate((labels < 0).astype(np.uint8), np.ones((reach, reach), np.uint8)) > 0
    for value in (0, 1):
        _, parts, stats, _ = cv2.connectedComponentsWithStats(
            (out == value).astype(np.uint8), connectivity=4)
        limit = np.full(len(stats), 0.015 if value == 0 else 0.004)
        limit[np.unique(parts[rim])] = 0.004
        small = stats[:, cv2.CC_STAT_AREA] < limit * box
        small[0] = False
        out[small[parts]] = 1 - value
    return out


def _wrapped(labels: np.ndarray, inset: int = 3) -> np.ndarray:
    """Colour-b pixels that go round the back: a hat, scarf or cuff, not a belly or clock face.

    In each row, a colour-b pixel wraps if its connected part reaches either end of the row's run
    of subject pixels. A scarf's hanging tail does not, so it stays on the front.
    """
    _, parts = cv2.connectedComponents((labels == 1).astype(np.uint8), connectivity=4)
    out = np.zeros(labels.shape, bool)
    for y in np.nonzero((parts > 0).any(axis=1))[0]:
        step = np.diff(np.concatenate([[0], (labels[y] >= 0).astype(np.int8), [0]]))
        for x0, x1 in zip(np.nonzero(step == 1)[0], np.nonzero(step == -1)[0], strict=True):
            k = min(inset, (x1 - x0 - 1) // 2)
            ends = [p for p in (parts[y, x0 + k], parts[y, x1 - 1 - k]) if p > 0]
            out[y, x0:x1] = np.isin(parts[y, x0:x1], ends)
    # A nose or cheek inside a wrapped part (a beard) is a front detail: the back has no hole.
    return ndimage.binary_fill_holes(out)


def vertex_regions(
    mesh: trimesh.Trimesh,
    labels: np.ndarray,
    bbox: tuple[int, int, int, int],
    wrap: bool = False,
) -> np.ndarray:
    """Per-vertex _REGION (float32 0/1) projected from the front reference image.

    u = 0 is the subject's left edge as the viewer sees it (-x), v = 0 its top (+y): the same
    mapping as anchors.anchors_from_uv with front "+z". Back faces read as the body colour;
    with `wrap`, colour-b parts that reach the side outline continue round the back.
    """
    if wrap:
        labels = _drop_specks(labels, bbox)
    labels = _drop_rim(labels, bbox, both=wrap)
    idx = ndimage.distance_transform_edt(labels < 0, return_distances=False, return_indices=True)
    filled = labels[idx[0], idx[1]].astype(np.uint8)
    filled = cv2.medianBlur(filled, 7)
    x, y, w, h = bbox
    v = mesh.vertices
    u = (v[:, 0] - v[:, 0].min()) / max(float(np.ptp(v[:, 0])), 1e-9)
    t = (v[:, 1].max() - v[:, 1]) / max(float(np.ptp(v[:, 1])), 1e-9)
    px = np.clip(np.rint(x + u * (w - 1)), 0, filled.shape[1] - 1).astype(np.int64)
    py = np.clip(np.rint(y + t * (h - 1)), 0, filled.shape[0] - 1).astype(np.int64)
    reg = filled[py, px].astype(np.float32)
    normals = mesh.vertex_normals
    back = normals[:, 2] < 0.0
    unseen = _wrapped(labels)[idx[0], idx[1]][py, px].astype(np.float32) if wrap else reg * 0
    reg[back] = unseen[back]
    # Front-facing but hidden from the front (under a chin or snout, behind a hand): the image
    # shows whatever covers them, so they read as the body colour too.
    front = np.nonzero(normals[:, 2] >= 0.0)[0]
    if front.size:
        eps = 1e-3 * float(np.ptp(v, axis=0).max())
        origins = v[front] + normals[front] * eps
        dirs = np.broadcast_to(np.array([0.0, 0.0, 1.0]), origins.shape)
        hidden = front[mesh.ray.intersects_any(origins, dirs)]
        reg[hidden] = unseen[hidden]
    return reg


def cylindrical_uv(
    vertices: np.ndarray, faces: np.ndarray, height: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cylindrical UV around +y, seam at -z. Returns (uv[V',2], faces, src[V']).

    src maps each output vertex to its input vertex; seam vertices appear twice, the copy with
    u + k. k (whole number) wraps the texture so its density around matches its density up.
    """
    theta = np.arctan2(vertices[:, 0], vertices[:, 2])  # 0 at +z, +-pi at -z
    radial = np.hypot(vertices[:, 0], vertices[:, 2])
    radius = float(radial.mean())
    k = max(1, int(round(2 * np.pi * radius / height)))
    u = k * (theta / (2 * np.pi) + 0.5)
    v = vertices[:, 1] / height
    n = len(vertices)
    # A vertex on the y axis has no angle: it is ignored by the seam test and split per face.
    pole = radial < 1e-3 * height
    out_faces = np.array(faces, dtype=np.int64, copy=True)
    fu = np.where(pole[out_faces], np.nan, u[out_faces])
    with np.errstate(invalid="ignore"):
        span = np.nanmax(fu, axis=1) - np.nanmin(fu, axis=1)
    extra: dict[int, int] = {}
    for fi in np.nonzero(span > k / 2)[0]:
        for j in range(3):
            vi = int(out_faces[fi, j])
            if not pole[vi] and u[vi] < k / 2:
                if vi not in extra:
                    extra[vi] = n + len(extra)
                out_faces[fi, j] = extra[vi]
    dup = np.fromiter(extra.keys(), dtype=np.int64, count=len(extra))
    uv = np.concatenate([np.stack([u, v], 1), np.stack([u[dup] + k, v[dup]], 1)])
    src = np.concatenate([np.arange(n, dtype=np.int64), dup])
    # Each pole corner gets its own copy, u = mean u of the face's other (seam-corrected) corners.
    pole_uv, pole_src = [], []
    m = len(src)
    face_pole = pole[src[out_faces]]
    for fi in np.nonzero(face_pole.any(axis=1) & ~face_pole.all(axis=1))[0]:
        corners = out_faces[fi]
        on = pole[src[corners]]
        mean_u = float(uv[corners[~on], 0].mean())
        for j in np.nonzero(on)[0]:
            vi = int(src[corners[j]])
            pole_uv.append((mean_u, v[vi]))
            pole_src.append(vi)
            out_faces[fi, j] = m + len(pole_src) - 1
    if pole_src:
        uv = np.concatenate([uv, np.asarray(pole_uv)])
        src = np.concatenate([src, np.asarray(pole_src, np.int64)])
    return uv.astype(np.float32), out_faces, src
