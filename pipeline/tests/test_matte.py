import cv2
import numpy as np
import pytest

from live_mascot_pipeline.matte import fg_bbox, flood_matte, to_rgba


def test_flood_matte_separates_subject(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    assert alpha.dtype == np.uint8
    assert alpha[0, 0] == 0 and alpha[-1, -1] == 0
    assert alpha[128, 128] == 255
    area = int((alpha > 0).sum())
    expected = np.pi * (256 * 0.32) ** 2
    assert abs(area - expected) / expected < 0.05


def test_eyes_and_belly_stay_opaque(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    assert alpha[int(128 - 256 * 0.05), int(128 - 256 * 0.1)] == 255  # left eye
    assert alpha[int(128 + 256 * 0.14), 128] == 255  # belly


def test_blank_image_raises():
    with pytest.raises(ValueError):
        flood_matte(np.full((32, 32, 3), 255, np.uint8))


def test_fg_bbox_and_rgba(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    x, y, w, h = fg_bbox(alpha)
    r = int(256 * 0.32)
    assert abs(x - (128 - r)) <= 2 and abs(w - 2 * r) <= 3
    assert abs(y - (128 - r)) <= 2 and abs(h - 2 * r) <= 3
    rgba = to_rgba(mascot_rgb, alpha)
    assert rgba.shape == (256, 256, 4) and rgba[0, 0, 3] == 0


def test_near_white_belly_opaque_on_grey_background(grey_mascot_rgb):
    alpha = flood_matte(grey_mascot_rgb)
    assert alpha[0, 0] == 0
    assert alpha[int(128 + 256 * 0.21), 128] == 255  # belly


def test_smooth_gradient_background_is_followed(mascot_rgb):
    # Real renders are never perfectly flat: lighting falls off across the backdrop.
    img = mascot_rgb.copy()
    grad = np.linspace(0, 30, 256).astype(np.int16)[None, :, None]
    bg = np.all(mascot_rgb == 255, axis=2)
    img[bg] = np.clip(255 - np.broadcast_to(grad, img.shape)[bg], 0, 255).astype(np.uint8)
    alpha = flood_matte(img)
    assert alpha[0, 0] == 0 and alpha[0, -1] == 0
    assert alpha[128, 128] == 255


def test_pooled_floor_light_is_background(grey_mascot_rgb):
    # A lighter, smoothly shaded floor patch under the subject that reaches the border.
    img = grey_mascot_rgb.astype(np.int16)
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    pool = np.clip(1 - np.hypot((xx - w * 0.6) / (w * 0.45), (yy - h) / (h * 0.6)), 0, 1)
    bg = np.all(grey_mascot_rgb == (217, 217, 217), axis=2)
    img[bg] += (pool[bg] * 25).astype(np.int16)[:, None]
    alpha = flood_matte(np.clip(img, 0, 255).astype(np.uint8))
    assert alpha[h - 1, int(w * 0.6)] == 0
    assert alpha[h // 2, w // 2] == 255


def test_busy_background_raises(mascot_rgb):
    rng = np.random.default_rng(0)
    img = mascot_rgb.copy()
    bg = np.all(mascot_rgb == 255, axis=2)
    img[bg] = rng.integers(0, 256, size=(int(bg.sum()), 3), dtype=np.uint8)
    with pytest.raises(ValueError):
        flood_matte(img)


def test_read_only_input(grey_mascot_rgb):
    # np.asarray(PIL.Image) is read-only; OpenCV 5 refuses to flood-fill a read-only array.
    ro = grey_mascot_rgb.copy()
    ro.setflags(write=False)
    alpha = flood_matte(ro)
    assert alpha[0, 0] == 0 and alpha.max() == 255
    assert not ro.flags.writeable


def test_floor_sliver_at_feet_is_dropped(grey_mascot_rgb):
    img = grey_mascot_rgb.copy()
    # 2 px light strip touching the bottom of the body (body bottom is y=209 at size 256)
    cv2.rectangle(img, (40, 208), (200, 209), (240, 240, 240), -1)
    alpha = flood_matte(img)
    assert alpha[209, 45] == 0
    assert alpha[150, 128] == 255


def test_thin_part_high_up_is_kept(grey_mascot_rgb):
    img = grey_mascot_rgb.copy()
    cv2.line(img, (128, 20), (128, 50), (255, 148, 102), 2)  # antenna stem above the head
    alpha = flood_matte(img)
    assert alpha[30, 128] == 255
