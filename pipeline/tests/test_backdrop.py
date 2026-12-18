import cv2
import numpy as np
import pytest

from live_mascot_pipeline.backdrop import backdrop_matte
from live_mascot_pipeline.eyes import find_eyes
from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.prep import prep2d


def _scene(body, cuff):
    """A stocking: coloured body, two eyes, and a cuff nearly the colour of the lit backdrop."""
    h = w = 512
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grey = 200 + 14 * yy / h - 10 * ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2)
    img = np.dstack([grey, grey, grey + 2])
    truth = np.zeros((h, w), np.uint8)
    cv2.rectangle(truth, (170, 190), (342, 440), 1, -1)
    cv2.rectangle(truth, (150, 110), (362, 190), 2, -1)
    img[truth == 1] = body
    img[truth == 2] = cuff
    for x in (215, 297):
        cv2.ellipse(img, (x, 260), (12, 17), 0, 0, 360, (22, 22, 24), -1)
    noise = np.random.default_rng(0).normal(0, 0.6, img.shape)
    img = cv2.GaussianBlur(img + noise, (0, 0), 1.0)
    return np.clip(img, 0, 255).astype(np.uint8), truth > 0


def test_keeps_a_white_cuff_the_flood_matte_eats():
    rgb, truth = _scene((205, 45, 50), (213, 213, 215))
    cuff = np.zeros_like(truth)
    cuff[115:185, 155:357] = True
    assert (flood_matte(rgb)[cuff] > 0).mean() < 0.5
    got = backdrop_matte(rgb) > 0
    assert got[cuff].mean() > 0.99
    # The matte sits 1-2 px inside the edge, which is ~5% of the area at this size.
    assert (got & truth).sum() / (got | truth).sum() > 0.93


def test_prep2d_uses_the_requested_matte():
    rgb, truth = _scene((205, 45, 50), (213, 213, 215))
    assert (prep2d(rgb, matte="backdrop").alpha > 0).sum() > 0.95 * truth.sum()


@pytest.mark.parametrize("body", [(105, 22, 25), (30, 38, 78), (22, 80, 48), (92, 52, 34)])
def test_eyes_on_dark_saturated_paint(body):
    rgb, truth = _scene(body, (240, 240, 240))
    eyes = find_eyes(rgb, np.where(truth, 255, 0).astype(np.uint8))
    assert [round(e.u, 1) for e in eyes] == [0.3, 0.7]


def test_rejects_a_blank_backdrop():
    with pytest.raises(ValueError, match="no subject"):
        backdrop_matte(np.full((256, 256, 3), 210, np.uint8))
