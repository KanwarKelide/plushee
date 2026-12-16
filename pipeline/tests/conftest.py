import cv2
import numpy as np
import pytest

ORANGE = (255, 148, 102)
CREAM = (255, 230, 207)
EYE = (30, 20, 18)


def draw_mascot(
    size: int = 256, bg=(255, 255, 255), belly=CREAM, belly_dy: float = 0.14
) -> np.ndarray:
    """White canvas, orange round body, cream belly, two dark eyes. RGB uint8."""
    img = np.full((size, size, 3), bg, np.uint8)
    c = size // 2
    cv2.circle(img, (c, c), int(size * 0.32), ORANGE, -1)
    cv2.ellipse(
        img,
        (c, int(c + size * belly_dy)),
        (int(size * 0.17), int(size * 0.11)),
        0,
        0,
        360,
        belly,
        -1,
    )
    for dx in (-1, 1):
        cv2.ellipse(
            img,
            (int(c + dx * size * 0.1), int(c - size * 0.05)),
            (int(size * 0.03), int(size * 0.045)),
            0,
            0,
            360,
            EYE,
            -1,
        )
    return img


@pytest.fixture
def mascot_rgb() -> np.ndarray:
    return draw_mascot()


NEAR_WHITE = (250, 248, 244)
GREY = (217, 217, 217)


@pytest.fixture
def grey_mascot_rgb() -> np.ndarray:
    """Grey background, near-white belly touching the body outline."""
    return draw_mascot(bg=GREY, belly=NEAR_WHITE, belly_dy=0.21)
