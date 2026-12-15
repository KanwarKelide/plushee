import numpy as np

from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.palette import two_colour_palette

from .conftest import CREAM, ORANGE


def close(a, b, tol=12):
    return all(abs(int(x) - int(y)) <= tol for x, y in zip(a, b, strict=True))


def test_palette_finds_body_and_belly(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    pal, labels = two_colour_palette(mascot_rgb, alpha)
    assert pal.shape == (2, 3)
    assert close(pal[0], ORANGE)  # a = larger region = body
    assert close(pal[1], CREAM)


def test_labels(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    _, labels = two_colour_palette(mascot_rgb, alpha)
    assert labels[0, 0] == -1  # background
    assert labels[128, 60] == 0  # body
    assert labels[int(128 + 256 * 0.14), 128] == 1  # belly
    assert labels[int(128 - 256 * 0.05), int(128 - 256 * 0.1)] == -1  # eye (dark) excluded


def test_single_colour_subject_duplicates():
    img = np.full((64, 64, 3), 255, np.uint8)
    img[16:48, 16:48] = (200, 50, 50)
    alpha = flood_matte(img)
    pal, labels = two_colour_palette(img, alpha)
    assert close(pal[0], (200, 50, 50)) and close(pal[1], (200, 50, 50))
    assert set(np.unique(labels)) <= {-1, 0, 1}
