import cv2
import numpy as np
import pytest

from live_mascot_pipeline.eyes import find_eyes, inpaint_marks
from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.palette import brightness

from .conftest import EYE


def test_finds_two_eyes_left_to_right(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    eyes = find_eyes(mascot_rgb, alpha)
    assert len(eyes) == 2
    left, right = eyes
    assert left.u < 0.5 < right.u
    # synthetic eyes sit at x = 128 -/+ 25.6 px inside a bbox from 46 to 210 (w=164)
    assert abs(left.u - (128 - 25.6 - 46) / 164) < 0.03
    assert abs(left.v - (128 - 12.8 - 46) / 164) < 0.03
    assert 0.01 < left.radius < 0.08


def test_no_eyes_raises():
    img = np.full((64, 64, 3), 255, np.uint8)
    img[16:48, 16:48] = (200, 50, 50)
    with pytest.raises(ValueError, match="eyes"):
        find_eyes(img, flood_matte(img))


def test_inpaint_removes_dark_marks(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    out = inpaint_marks(mascot_rgb, alpha)
    lum = brightness(out.astype(np.float32))
    assert lum[alpha > 0].min() > 60
    assert np.array_equal(out[0, 0], mascot_rgb[0, 0])  # background untouched


def test_nose_blob_between_and_below_is_not_an_eye(mascot_rgb):
    img = mascot_rgb.copy()
    cv2.circle(img, (130, 140), 12, EYE, -1)  # bigger than either eye, between and below
    eyes = find_eyes(img, flood_matte(img))
    left, right = eyes
    assert abs(left.v - right.v) < 0.02
    assert abs(left.v - (128 - 12.8 - 46) / 164) < 0.03
    assert left.u < 0.4 and right.u > 0.6


def test_inpaint_removes_eye_including_highlight(mascot_rgb):
    img = mascot_rgb.copy()
    eyes = [(102, 115), (153, 115)]  # draw_mascot eye centres at size 256 (int-truncated)
    for ex, ey in eyes:
        cv2.circle(img, (ex - 2, ey - 4), 3, (255, 255, 255), -1)  # white highlight
    alpha = flood_matte(img)
    out = inpaint_marks(img, alpha)
    orange = np.array([255, 148, 102], np.int16)
    for ex, ey in eyes:
        patch = out[ey - 12 : ey + 13, ex - 9 : ex + 10].astype(np.int16)
        assert np.abs(patch - orange).max() < 40
