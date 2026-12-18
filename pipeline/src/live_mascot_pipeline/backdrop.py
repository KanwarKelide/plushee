"""Alpha matte by fitting the backdrop, for subjects the flood matte (matte.py) damages.

The flood matte eats paint that is nearly the backdrop's colour (white fur trim, pale blue snow)
and takes navy legs for floor. Here the backdrop is fitted as a smooth surface instead, so a
CIELAB distance of 3 already counts as subject, and the fill cannot pass gaps in the outline
narrower than its brush. Grey subjects (an elephant) do worse than with the flood matte, so a
catalogue entry opts in with `"matte": "backdrop"`.
"""

from __future__ import annotations

import cv2
import numpy as np

from .matte import _drop_floor_slivers, _floor_like, _lab, _trim_sole_skirt


def fit_backdrop(rgb: np.ndarray, scale: int = 8, degree: int = 4) -> np.ndarray:
    """Float32 HxWx3: a polynomial surface through the frame, refitted on its inliers."""
    h, w = rgb.shape[:2]
    small = cv2.resize(rgb, (w // scale, h // scale), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    yy, xx = np.mgrid[0:sh, 0:sw]
    x, y = xx / sw * 2 - 1, yy / sh * 2 - 1
    terms = [x**i * y**j for i in range(degree + 1) for j in range(degree + 1 - i)]
    basis = np.stack(terms, -1).reshape(sh * sw, -1)
    pixels = small.astype(np.float32).reshape(-1, 3)
    frame = ((np.abs(x) > 0.8) | (y < -0.88) | (y > 0.93)).ravel()
    use = frame
    for _ in range(6):
        coef = np.linalg.lstsq(basis[use], pixels[use], rcond=None)[0]
        err = np.abs(basis @ coef - pixels).max(1)
        near = cv2.dilate(use.reshape(sh, sw).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        use = ((err < 5) & near.ravel()) | (frame & (err < 10))
        if use.sum() < 4 * basis.shape[1]:
            raise ValueError("background not plain")
    surface = (basis @ coef).reshape(sh, sw, 3).astype(np.float32)
    return np.clip(cv2.resize(surface, (w, h), interpolation=cv2.INTER_CUBIC), 0, 255)


def _gradient(lab: np.ndarray) -> np.ndarray:
    soft = cv2.GaussianBlur(lab, (0, 0), 1.2)
    total = np.zeros(lab.shape[:2], np.float32)
    for k in range(3):
        dx = cv2.Sobel(soft[..., k], cv2.CV_32F, 1, 0)
        total += np.hypot(dx, cv2.Sobel(soft[..., k], cv2.CV_32F, 0, 1))
    return total / 8


def _largest(mask: np.ndarray) -> np.ndarray:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=4)
    if n <= 1:
        raise ValueError("no subject found")
    return labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))


def backdrop_matte(
    rgb: np.ndarray, tol: float = 3.0, edge: float = 0.7, brush: int = 6
) -> np.ndarray:
    """Return a uint8 alpha (0 background / 255 subject) for an RGB uint8 image."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError("expected an RGB uint8 image")
    h, w = rgb.shape[:2]
    lab = _lab(rgb)
    diff = lab - cv2.cvtColor(fit_backdrop(rgb) / 255.0, cv2.COLOR_RGB2Lab)
    dist = np.linalg.norm(diff, axis=2)
    rows = np.nonzero((dist > 15).sum(1) > 0.02 * w)[0]
    if rows.size == 0:
        raise ValueError("no subject found")
    top, bottom = int(rows.min()), int(rows.max())
    row = np.arange(h)[:, None]
    feet = row >= bottom - 0.14 * (bottom - top)
    soles = row > bottom - 0.09 * (bottom - top)

    # Contact shadow is far from the backdrop but smooth and weakly tinted, so near the feet only
    # an edge or a real colour is a wall.
    outline = _gradient(lab) > edge
    wall = outline | np.where(feet, np.hypot(diff[..., 1], diff[..., 2]) > 22, dist > tol)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(wall.astype(np.uint8), connectivity=8)
    wall &= stats[labels, cv2.CC_STAT_AREA] > 150  # specks of noise
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * brush + 1,) * 2)
    _, labels = cv2.connectedComponents(1 - cv2.dilate(wall.astype(np.uint8), kernel),
                                        connectivity=4)
    ids = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    outside = cv2.dilate(np.isin(labels, ids[ids > 0]).astype(np.uint8), kernel) > 0
    outside &= ~wall

    # Backdrop sealed between the legs: backdrop-coloured, low, and on the centre line.
    cols = np.nonzero((~outside).any(0))[0]
    mid, width = (cols.min() + cols.max()) / 2, np.ptp(cols)
    pocket = ~wall & ~outside & (dist < 6) & feet
    n, labels, stats, cents = cv2.connectedComponentsWithStats(pocket.astype(np.uint8),
                                                               connectivity=4)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] > 60 and abs(cents[i][0] - mid) < 0.12 * width:
            outside |= labels == i

    # The outline wall straddles the true edge: give its outer pixel back to the outside.
    subject = cv2.dilate(outside.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0
    ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    subject = _largest(cv2.morphologyEx(subject.astype(np.uint8), cv2.MORPH_OPEN, ell) > 0)
    if subject[0].any() or subject[:, 0].any() or subject[:, -1].any():
        raise ValueError("subject touches image border: background not plain")
    # Shadow left at the soles, warmed by the feet's bounce light once it is darker than the
    # backdrop. Bluish pixels are paint (snow), black ones are shoes.
    warm = _floor_like(lab, max_chroma=26.0, max_hue=100.0) & (diff[..., 0] < -3)
    shadow = (subject & soles & ((_floor_like(lab) & (diff[..., 0] < 1)) | warm)
              & (lab[..., 0] > 45) & (lab[..., 2] > -4))
    shadow = cv2.morphologyEx(shadow.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    subject = _trim_sole_skirt(rgb, _largest(subject & (shadow == 0)))
    return np.where(_drop_floor_slivers(subject), 255, 0).astype(np.uint8)
