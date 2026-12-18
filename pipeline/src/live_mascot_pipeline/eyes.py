"""Find the two eyes in a flat mascot image, then paint dark facial marks out.

Eye positions are returned normalised to the subject's bounding box (u from the left,
v from the top), so they can be raycast onto the 3D mesh's front projection.

A mark is found in two steps. Pixels darker than `dark_thresh` are seeds. Soft studio light
turns the lit part of a glossy black eye grey (brightness 60-120), so a fixed threshold only
catches the shaded part: one eye of a pair can come out a fifth of its size. Each seed is
therefore grown, inside a window around it, to an Otsu threshold between the mark and the skin
around it. The grown marks give both the eye radius and the inpaint mask.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt

from .matte import fg_bbox
from .palette import brightness


@dataclass(frozen=True)
class Eye:
    u: float
    v: float
    radius: float  # normalised to bbox width


def _dark_mask(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float) -> np.ndarray:
    return ((alpha > 0) & (brightness(rgb.astype(np.float32)) < dark_thresh)).astype(np.uint8)


def _grown_marks(
    rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float, max_thresh: float = 150.0
) -> tuple[np.ndarray, np.ndarray]:
    """uint8 masks (marks, creases): seeds below `dark_thresh` grown to a local Otsu threshold.

    Marks are grown seeds with interiors (eye highlights) filled. A seed whose growth reaches
    the edge of its window or the subject's outline is a shadow crease, returned ungrown in
    `creases`. Seeds as large as
    a body outline are skipped.
    """
    lum = brightness(rgb.astype(np.float32))
    subject = alpha > 0
    seeds = _dark_mask(rgb, alpha, dark_thresh)
    _, _, w, h = fg_bbox(alpha)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(seeds, connectivity=8)
    grown = np.zeros_like(seeds)
    creases = np.zeros_like(seeds)
    # A few pixels in from the outline: a mark has skin all round it, a crease opens onto a gap.
    outline = cv2.dilate((~subject).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    H, W = seeds.shape
    for i in range(1, n):
        x0, y0, ww, hh, area = stats[i]
        if area >= 0.05 * w * h:
            continue
        pad = max(ww, hh)
        xa, xb = max(0, x0 - pad), min(W, x0 + ww + pad)
        ya, yb = max(0, y0 - pad), min(H, y0 + hh + pad)
        win_lum = lum[ya:yb, xa:xb]
        win_sub = subject[ya:yb, xa:xb]
        vals = np.clip(win_lum[win_sub], 0, 255).astype(np.uint8)
        t, _ = cv2.threshold(vals.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        t = float(np.clip(t, dark_thresh, max_thresh))
        cand = ((win_lum < t) & win_sub).astype(np.uint8)
        seed = labels[ya:yb, xa:xb] == i
        _, cl = cv2.connectedComponents(cand, connectivity=8)
        keep = np.unique(cl[seed])
        blob = np.isin(cl, keep[keep > 0])
        # A mark is a blob enclosed by lighter skin. Growth that runs to the window's edge or
        # to the outline has followed a shadow (a crease between arm and body), not a mark.
        edge = np.zeros_like(blob)
        if ya > 0:
            edge[0] = True
        if yb < H:
            edge[-1] = True
        if xa > 0:
            edge[:, 0] = True
        if xb < W:
            edge[:, -1] = True
        if (blob & edge).any() or (blob & outline[ya:yb, xa:xb]).any():
            creases[ya:yb, xa:xb] |= seed.astype(np.uint8)
        else:
            grown[ya:yb, xa:xb] |= blob.astype(np.uint8)
    contours, _ = cv2.findContours(grown, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(grown)
    cv2.drawContours(filled, contours, -1, 1, thickness=cv2.FILLED)
    filled[~subject] = 0
    return filled, creases


def find_eyes(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0) -> list[Eye]:
    x, y, w, h = fg_bbox(alpha)
    marks, _ = _grown_marks(rgb, alpha, dark_thresh)
    n, _, stats, cents = cv2.connectedComponentsWithStats(marks, connectivity=8)
    area_total = float(w * h)
    cands = []
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cy = cents[i][1]
        if not (0.0005 * area_total <= area <= 0.05 * area_total):
            continue
        if cy > y + 0.75 * h:  # eyes are in the upper three quarters
            continue
        cands.append((area, cents[i]))
    if len(cands) < 2:
        raise ValueError("could not find two eyes")
    cands.sort(key=lambda c: -c[0])
    top = cands[:4]
    mid_x = x + w / 2
    best = None
    for i in range(len(top)):
        for j in range(i + 1, len(top)):
            a, b = sorted((top[i], top[j]), key=lambda c: c[1][0])
            if not (a[1][0] < mid_x < b[1][0]):
                continue
            dv = abs(a[1][1] - b[1][1]) / h
            if best is None or dv < best[0]:
                best = (dv, (a, b))
    if best is None or best[0] >= 0.1:
        raise ValueError("could not find two eyes")
    two = best[1]
    eyes = []
    for area, (cx, cy) in two:
        eyes.append(Eye(u=(cx - x) / w, v=(cy - y) / h, radius=float(np.sqrt(area / np.pi)) / w))
    return eyes


def _mark_mask(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float) -> np.ndarray:
    """Grown dark facial marks, interiors filled, dilated over the rim and the shading halo.

    The halo (ambient occlusion round a glossy eye) is ~2% of the bbox width wide on klein
    renders; a narrower mask makes the inpaint carry that darker ring into the eye. Creases
    keep the old narrow dilation: a wide one near the outline smears backdrop into the body.
    """
    marks, creases = _grown_marks(rgb, alpha, dark_thresh)
    _, _, w, _ = fg_bbox(alpha)
    k = max(5, int(0.035 * w) | 1)
    kc = max(5, int(0.012 * w) | 1)
    ell = cv2.MORPH_ELLIPSE
    mask = cv2.dilate(marks * 255, cv2.getStructuringElement(ell, (k, k)))
    mask |= cv2.dilate(creases * 255, cv2.getStructuringElement(ell, (kc, kc)))
    mask[alpha == 0] = 0
    return mask


def inpaint_marks(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0) -> np.ndarray:
    """Paint over facial marks so the 3D model sees a clean body (no eye dents)."""
    mask = _mark_mask(rgb, alpha, dark_thresh)
    radius = max(5, int(0.012 * fg_bbox(alpha)[2]))
    # Never sample the backdrop: a mark near the outline would pull grey into the body.
    # Every backdrop pixel takes the colour of its nearest subject pixel first.
    _, (iy, ix) = distance_transform_edt(alpha == 0, return_indices=True)
    src = rgb[iy, ix]
    bgr = cv2.cvtColor(src, cv2.COLOR_RGB2BGR)
    out = cv2.inpaint(bgr, mask, radius, cv2.INPAINT_TELEA)
    out = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
    out[alpha == 0] = rgb[alpha == 0]
    return out
