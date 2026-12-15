"""Alpha matte for a subject on a plain background, with no ML model.

Generated mascot images are rendered on a plain light-grey background (see prompt.py), so
flood-filling from the four corners separates background from subject. Two fills are combined:
one within a fixed range of the corner colour, and one that follows smooth shading pixel by
pixel (light pooling on the floor, fall-off across the backdrop), which a fixed range misses.
Cream-tinted pixels are a wall for both fills, and sharp edges are a wall for the shading fill,
so neither can bite into a lit cream head whose edge is nearly as light as the backdrop.
Regions enclosed by the subject (eyes, belly) are never reached by the fill, so they stay opaque.
"""

from __future__ import annotations

import cv2
import numpy as np


def flood_matte(
    rgb: np.ndarray,
    tol: int = 12,
    step: int = 2,
    chroma: int = 10,
    cream_chroma: float = 4.0,
    edge: float = 8.0,
) -> np.ndarray:
    """Return a uint8 alpha (0 background / 255 subject) for an RGB uint8 image."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError("expected an RGB uint8 image")
    h, w = rgb.shape[:2]
    img = np.array(rgb, order="C", copy=True)  # writable: OpenCV 5 rejects read-only arrays
    # Lit cream edges on klein renders are RGB (215-227, 213-218, 204-208): within `tol` of a
    # bottom corner, which floor light makes ~10 levels brighter than the top ones, so the fixed
    # fill ate them (5/20 images). They are CIELAB hue 75-180 at chroma > 4, which the backdrop
    # (bluish) and the floor (grey or warm, hue < 75) never are, so they become a wall.
    cream = _cream_like(_lab(rgb), cream_chroma)
    mask = np.zeros((h + 2, w + 2), np.uint8)
    mask[1:-1, 1:-1][cream] = 1  # mask non-zero = never filled
    corners = ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))
    fixed = 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
    for x, y in corners:
        if mask[y + 1, x + 1] == 0:
            cv2.floodFill(img, mask, (x, y), (0, 0, 0), (tol,) * 3, (tol,) * 3, fixed)
    # Follow smooth shading: each pixel may differ from its filled neighbour by at most `step`.
    # Only near-neutral pixels (the grey backdrop and floor) may be crossed: tinted pixels
    # (body, belly, highlights on them) become a wall, so the fill cannot leak into the subject.
    # Near-neutral cream (chroma 2-4, a shaded cheek) passes that wall, and the shading fill
    # reached it by walking along the anti-aliased outline, whose pixels change slowly along
    # the edge. Pixels whose 3x3 neighbourhood spans more than `edge` grey levels are outline,
    # not backdrop (backdrop p99.9 is 4-7, pooled floor light 9-11 only at its rim), so they
    # become a wall too.
    grey = rgb.astype(np.float32).mean(axis=2)
    k3 = np.ones((3, 3), np.uint8)
    outline = (cv2.dilate(grey, k3) - cv2.erode(grey, k3)) > edge
    neutral = ((img.max(axis=2).astype(np.int16) - img.min(axis=2)) <= chroma) & ~cream & ~outline
    walled = np.where(neutral[..., None], img, 0).astype(np.uint8)
    floating = np.zeros_like(mask)
    floating[1:-1, 1:-1][~neutral] = 1  # mask non-zero = never filled
    for x, y in corners:
        if floating[y + 1, x + 1] == 0:
            cv2.floodFill(walled, floating, (x, y), (0, 0, 0), (step,) * 3, (step,) * 3,
                          4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    subject = ((mask[1:-1, 1:-1] != 255) & (floating[1:-1, 1:-1] != 255)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(subject, connectivity=4)
    if n <= 1:
        raise ValueError("no subject found")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    region = labels == largest
    if region[0].any() or region[-1].any() or region[:, 0].any() or region[:, -1].any():
        raise ValueError("subject touches image border: background not plain")
    region = _drop_floor(rgb, region)
    region = _trim_sole_skirt(rgb, region)
    region = _drop_floor_slivers(region)
    return np.where(region, 255, 0).astype(np.uint8)


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2Lab)


def _cream_like(lab: np.ndarray, min_chroma: float) -> np.ndarray:
    """Yellow-side tint (CIELAB hue 75-180 deg) above `min_chroma`: cream paint, lit or shaded."""
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1]))
    return (np.hypot(lab[..., 1], lab[..., 2]) > min_chroma) & (hue >= 75.0) & (hue <= 180.0)


def _floor_like(lab: np.ndarray, max_chroma: float = 14.0, max_hue: float = 75.0) -> np.ndarray:
    """Pixels that look like the floor: grey, or grey warmed by the subject's bounce light.

    Measured on klein renders: the floor under the feet is CIELAB chroma 1-8 at hue 35-65 deg
    (a faint red-orange cast), the backdrop is chroma ~1 with b* < 0, while cream paints and
    bellies are chroma 7-13 at hue 90-105 deg (yellow-green), and the orange body is chroma 24+.
    Chroma alone cannot split floor from cream; hue can.
    """
    a, b = lab[..., 1], lab[..., 2]
    chroma = np.hypot(a, b)
    hue = np.degrees(np.arctan2(b, a))
    # Cream sits at hue 75-180 (b* > 0, yellow side). Everything else that is pale is floor or
    # backdrop: warm grey (hue < 75) or the cool, bluish backdrop (b* < 0).
    # Below chroma 4 hue is noise, so grey no lighter than the backdrop (L* < 92) counts too;
    # a white paint is lighter than that.
    tinted = (chroma < max_chroma) & ~((hue >= max_hue) & (hue <= 180.0))
    return tinted | ((chroma < 4.0) & (lab[..., 0] < 92.0))


def _drop_floor(
    rgb: np.ndarray, region: np.ndarray, band: float = 0.3, gap_frac: float = 0.07
) -> np.ndarray:
    """Remove floor and backdrop pockets that the shading fill left in the bottom band.

    The shading fill walls off any pixel with RGB spread > `chroma`, so floor tinted by the
    subject's bounce light (spread 15-25) survives it as wide plates under the feet, and the
    backdrop seen between the legs survives as a pocket sealed by those plates. Floor-like
    pixels are found by hue (see `_floor_like`). A floor-like component in the band is dropped
    when it touches the outside, or when it is grey on average (mean chroma < 9, unlike a pale
    highlight on the body) and lies within `gap_frac` of the image size from the outside: the
    contact shadow between the feet is warm enough to pass for body (chroma 15-30), so it seals
    pockets 1-5.5% of the image size deep on klein renders. Cream never matches, so white paws
    and low bellies stay. A grey paint (chroma < 4) at the feet would match: not handled.
    """
    ys = np.nonzero(region)[0]
    top, bottom = int(ys.min()), int(ys.max())
    start = int(bottom - band * (bottom - top))
    lab = _lab(rgb[start:])
    sub = region[start:]
    cand = (sub & _floor_like(lab)).astype(np.uint8)
    n, labels = cv2.connectedComponents(cand, connectivity=4)
    if n <= 1:
        return region
    # Distance from each subject pixel to the nearest outside pixel.
    dist = cv2.distanceTransform(sub.astype(np.uint8), cv2.DIST_L2, 5)
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    ids = labels.ravel()
    count = np.bincount(ids, minlength=n)
    nearest = np.full(n, np.inf)
    np.minimum.at(nearest, ids, dist.ravel())
    touch = nearest <= 1.5
    close = nearest <= gap_frac * max(region.shape)
    grey = np.bincount(ids, weights=chroma.ravel(), minlength=n) / np.maximum(count, 1) < 9.0
    drop_id = touch | (close & grey)
    drop_id[0] = False
    out = region.copy()
    out[start:] &= ~drop_id[labels]
    return out


def _trim_sole_skirt(
    rgb: np.ndarray, region: np.ndarray, depth_frac: float = 0.025, lift: float = 12.0
) -> np.ndarray:
    """Cut the strip of floor left directly under each sole.

    Under a foot the floor carries the foot's bounce colour (warm under orange, yellowish under
    cream), so neither the fill nor `_drop_floor` removes it, and the vertical opening keeps it
    because it continues the foot's column. The sole's contact line is the darkest pixel of each
    column near the bottom; floor below it is lighter. In each column, within `depth_frac` of the
    image size above the lowest subject pixel, everything below the darkest pixel is dropped when
    the bottom pixel is more than `lift` L* lighter than it.
    """
    depth = max(2, int(depth_frac * max(region.shape)))
    ys = np.nonzero(region)[0]
    bottom = int(ys.max())
    y0 = max(0, bottom - 2 * depth)
    sub = region[y0 : bottom + 1].copy()
    light = _lab(rgb[y0 : bottom + 1])[..., 0]
    for x in np.nonzero(sub.any(axis=0))[0]:
        col = sub[:, x]
        low = int(np.nonzero(col)[0].max())
        top = low
        while top > 0 and col[top - 1] and low - top < depth:
            top -= 1
        if low - top < 2:
            continue
        seg = light[top : low + 1, x]
        dark = top + int(np.argmin(seg))
        if light[low, x] - light[dark, x] > lift and dark < low:
            sub[dark + 1 : low + 1, x] = False
    out = region.copy()
    out[y0 : bottom + 1] = sub
    return out


def _drop_floor_slivers(
    region: np.ndarray, band: float = 0.15, k_frac: float = 0.012, v_frac: float = 0.03
) -> np.ndarray:
    """Open the bottom band so thin floor slivers fall away, then keep the largest part.

    Two openings: a round one (`k_frac`) for slivers of any direction, and a vertical one
    (`v_frac`) for the warm contact-shadow strips beside the feet. Those are as warm as the
    body (CIELAB chroma 15-30), so `_drop_floor` cannot tell them by colour, but they are wide
    and only 1% of the image tall, while a leg or foot is a tall column.
    Limited to the bottom band so thin parts higher up (an antenna stem) are not removed.
    """
    ys = np.nonzero(region)[0]
    top, bottom = int(ys.min()), int(ys.max())
    start = int(bottom - band * (bottom - top))
    k = max(3, int(k_frac * max(region.shape)) | 1)
    m = region.astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, kernel)
    kv = max(3, int(v_frac * max(region.shape)) | 1)
    opened = cv2.morphologyEx(opened, cv2.MORPH_OPEN, np.ones((kv, 1), np.uint8))
    m[start:] = opened[start:]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    if n <= 1:
        raise ValueError("no subject found")
    return labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))


def fg_bbox(alpha: np.ndarray) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the opaque region."""
    ys, xs = np.nonzero(alpha)
    if xs.size == 0:
        raise ValueError("empty alpha")
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    return x0, y0, x1 - x0 + 1, y1 - y0 + 1


def to_rgba(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return np.dstack([rgb, alpha]).astype(np.uint8)
