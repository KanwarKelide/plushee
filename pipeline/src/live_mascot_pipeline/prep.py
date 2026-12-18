"""Prep2D stage: one reference image -> cutout, clean RGBA, region labels, eyes, bbox."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from .backdrop import backdrop_matte
from .eyes import Eye, find_eyes, inpaint_marks
from .matte import fg_bbox, flood_matte, to_rgba
from .palette import two_colour_palette

Matte = Literal["flood", "backdrop"]


@dataclass(frozen=True)
class Prep:
    rgba: np.ndarray  # uint8 HxWx4, marks painted out: the ShapeFromImage input
    alpha: np.ndarray  # uint8 HxW, 0 or 255
    labels: np.ndarray  # int8 HxW: 0 = colour a, 1 = colour b, -1 = background
    palette: np.ndarray  # uint8 [2,3], measured (shaded) colours a, b
    eyes: list[Eye]
    bbox: tuple[int, int, int, int]  # x, y, w, h of the subject


def prep2d(rgb: np.ndarray, matte: Matte = "flood") -> Prep:
    alpha = backdrop_matte(rgb) if matte == "backdrop" else flood_matte(rgb)
    eyes = find_eyes(rgb, alpha)
    clean = inpaint_marks(rgb, alpha)
    palette, labels = two_colour_palette(clean, alpha)
    return Prep(to_rgba(clean, alpha), alpha, labels, palette, eyes, fg_bbox(alpha))
