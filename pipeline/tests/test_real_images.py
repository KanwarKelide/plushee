"""Regression tests on real reference images (FLUX.2 klein spike outputs, downscaled to 384²).

Every subject is orange + cream on a light-grey backdrop under soft studio light.
Points are (x, y) in the 384² fixture.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest

from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.prep import prep2d

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> np.ndarray:
    return cv2.cvtColor(cv2.imread(str(FIX / f"klein_{name}.png")), cv2.COLOR_BGR2RGB)


@pytest.fixture(scope="module")
def preps():
    return {n: prep2d(load(n)) for n in ("0_1", "2_1", "3_1", "5_2", "8_2")}


# name -> (orange body points incl. lit and shaded, cream points)
LABEL_POINTS = {
    "0_1": ([(110, 90), (275, 180), (130, 310), (240, 315)], [(190, 240), (160, 225)]),
    "2_1": ([(190, 75), (110, 140), (225, 300), (265, 140)], [(190, 190), (190, 250), (155, 335)]),
    "3_1": ([(110, 140), (280, 140), (210, 320), (180, 70)], [(190, 250), (190, 180)]),
    "5_2": ([(170, 50), (280, 200), (80, 250), (230, 330)], [(130, 140), (190, 260), (250, 140)]),
    "8_2": ([(190, 270), (250, 280), (230, 320), (120, 260)], [(190, 90), (290, 170), (100, 170)]),
}


@pytest.mark.parametrize("name", sorted(LABEL_POINTS))
def test_labels_follow_paint_not_shading(preps, name):
    p = preps[name]
    orange, cream = LABEL_POINTS[name]
    o = {int(p.labels[y, x]) for x, y in orange}
    c = {int(p.labels[y, x]) for x, y in cream}
    assert len(o) == 1 and len(c) == 1 and o != c and -1 not in o | c, (o, c)
    # the palette entry of the orange label is warmer than the cream one
    po, pc = p.palette[o.pop()].astype(int), p.palette[c.pop()].astype(int)
    assert (po[0] - po[2]) > (pc[0] - pc[2]) + 30


def _floor_like(rgb: np.ndarray) -> np.ndarray:
    """Near-neutral or faintly warm grey (the floor), as opposed to cream (yellow-green tint)."""
    lab = cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2Lab)
    a, b = lab[..., 1], lab[..., 2]
    chroma = np.hypot(a, b)
    hue = np.degrees(np.arctan2(b, a))
    return (chroma < 10) & ((b < 0) | (hue < 75))


@pytest.mark.parametrize("name", ["0_1", "2_1", "5_2", "8_2"])
def test_no_floor_under_the_feet(preps, name):
    p = preps[name]
    x, y, w, h = p.bbox
    band = np.zeros_like(p.alpha, bool)
    band[y + int(0.85 * h) :] = True
    floor = (p.alpha > 0) & band & _floor_like(load(name))
    assert floor.sum() < 0.002 * w * h, int(floor.sum())


def test_white_paws_are_kept(preps):
    p = preps["2_1"]
    for x, y in [(150, 335), (230, 335), (145, 330), (240, 328)]:  # cream paws of the cat
        assert p.alpha[y, x] == 255, (x, y)


def _lum(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


ALL = ("0_1", "2_1", "3_1", "5_2", "8_2")


@pytest.mark.parametrize("name", ALL)
def test_eyes_are_painted_out(preps, name):
    p = preps[name]
    x, y, w, h = p.bbox
    lum = _lum(p.rgba[..., :3].astype(np.float32))
    yy, xx = np.mgrid[0 : lum.shape[0], 0 : lum.shape[1]]
    for e in p.eyes:
        cx, cy, r = x + e.u * w, y + e.v * h, e.radius * w
        disc = (np.hypot(xx - cx, yy - cy) <= 1.3 * r) & (p.alpha > 0)
        assert lum[disc].min() > 100, (e, float(lum[disc].min()))


@pytest.mark.parametrize("name", ALL)
def test_face_has_no_dark_marks_left(preps, name):
    # eyes, mouth and nose all live between the eyes and a few eye radii below them
    p = preps[name]
    x, y, w, h = p.bbox
    left, right = p.eyes
    r = max(left.radius, right.radius) * w
    x0, x1 = int(x + left.u * w - 1.5 * r), int(x + right.u * w + 1.5 * r)
    y0 = int(y + min(left.v, right.v) * h - 1.5 * r)
    y1 = int(y + max(left.v, right.v) * h + 4 * r)
    lum = _lum(p.rgba[y0:y1, x0:x1, :3].astype(np.float32))
    face = p.alpha[y0:y1, x0:x1] > 0
    assert (lum[face] < 90).sum() == 0, int((lum[face] < 90).sum())


@pytest.mark.parametrize("name", ALL)
def test_eye_radii_match(preps, name):
    left, right = preps[name].eyes
    ratio = max(left.radius, right.radius) / min(left.radius, right.radius)
    assert ratio < 1.3, (left.radius, right.radius)


# Points inside the lit cream head, near its top-left outline: the lit edge is near-neutral
# and blends smoothly into the backdrop, so a fill that follows shading can bite into it.
HEAD_POINTS = {
    "1_2": [(113, 158), (114, 141), (115, 126)],
    "8_2": [(115, 90), (71, 141), (108, 110)],
}


@pytest.mark.parametrize("name", sorted(HEAD_POINTS))
def test_cream_head_is_not_bitten(name):
    alpha = flood_matte(load(name))
    for x, y in HEAD_POINTS[name]:
        assert alpha[y, x] == 255, (x, y)
