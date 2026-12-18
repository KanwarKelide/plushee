"""Snap a mascot image to two character colours (a = body, b = secondary).

Pixels are clustered on CIELAB (a*, b*) with lightness ignored, and chroma capped at
`CHROMA_CAP`. Studio lighting shifts lightness far more than hue, so clustering on raw RGB splits
a lit body from its shaded side. Highlights also wash a body colour's chroma out (lit orange has
chroma ~24, shaded orange ~69), so chroma is capped: above the cap only hue counts, below it
near-neutral paints (cream, chroma < 12) stay apart from tinted ones.
"""

from __future__ import annotations

import cv2
import numpy as np

CHROMA_CAP = 20.0


def brightness(rgb: np.ndarray) -> np.ndarray:
    """Brightest channel: black eyes are low in all three, while shaded red, navy, green or brown
    paint keeps one channel up. Luminance scored that paint as dark as an eye."""
    return rgb.max(axis=-1)


def two_colour_palette(
    rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0, iters: int = 12
) -> tuple[np.ndarray, np.ndarray]:
    """Return (palette uint8[2,3], labels int8[H,W]) with labels 0=a, 1=b, -1=bg/dark marks.

    Dark pixels (eyes, mouth) are excluded: they are facial marks the runtime redraws.
    Colour a is the larger cluster. Palette colours are each cluster's median RGB.
    """
    px_mask = (alpha > 0) & (brightness(rgb.astype(np.float32)) >= dark_thresh)
    labels = np.full(alpha.shape, -1, np.int8)
    if not px_mask.any():
        raise ValueError("no colour pixels in subject")
    rgb_px = rgb[px_mask]
    lab = cv2.cvtColor(np.ascontiguousarray(rgb_px[None]).astype(np.float32) / 255.0,
                       cv2.COLOR_RGB2Lab)[0]
    ab = lab[:, 1:]  # (a*, b*): lightness ignored
    chroma = np.hypot(ab[:, 0], ab[:, 1])[:, None]
    pts = ab * np.minimum(1.0, CHROMA_CAP / np.maximum(chroma, 1e-6))
    c0 = np.median(pts, axis=0)
    # The farthest pixel can be a stray white edge, whose cluster stays tiny and hides the real
    # second colour (a gift's ribbon). Start from nearer pixels too and keep the tightest split.
    by_distance = np.argsort(((pts - c0) ** 2).sum(1), kind="stable")
    best = np.inf
    for q in (1.0, 0.98, 0.9, 0.75):
        trial = np.stack([c0, pts[by_distance[int(q * (len(pts) - 1))]]])
        for _ in range(iters):
            d = ((pts[:, None, :] - trial[None, :, :]) ** 2).sum(-1)
            near = np.argmin(d, axis=1)
            for k in (0, 1):
                if np.any(near == k):
                    trial[k] = pts[near == k].mean(0)
        spread = float(d.min(axis=1).sum())
        if spread < 0.99 * best:
            best, centres, assign = spread, trial, near
    counts = np.bincount(assign, minlength=2)
    # Effectively one colour: the second cluster is tiny, or the two chroma centres are close.
    if counts.min() < 0.02 * counts.sum() or np.hypot(*(centres[0] - centres[1])) < 6.0:
        assign = np.zeros_like(assign)
        counts = np.array([pts.shape[0], 0])
    order = np.argsort(-counts, kind="stable")  # larger cluster first
    remap = np.empty(2, np.int64)
    remap[order] = [0, 1]
    assign = remap[assign]
    labels[px_mask] = assign.astype(np.int8)
    a = np.median(rgb_px[assign == 0], axis=0)
    b = np.median(rgb_px[assign == 1], axis=0) if np.any(assign == 1) else a
    return np.clip(np.rint(np.stack([a, b])), 0, 255).astype(np.uint8), labels
