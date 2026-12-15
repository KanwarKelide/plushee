"""GPU stage interfaces. A better model slots in behind one without touching the contract."""

from __future__ import annotations

from typing import Protocol

import numpy as np
import trimesh


class TextToImage(Protocol):
    def __call__(self, prompt: str, seed: int) -> np.ndarray | None:
        """RGB uint8 HxWx3, or None when the model produced a black or NaN image."""


class ShapeFromImage(Protocol):
    def __call__(self, rgba_path: str, seed: int) -> trimesh.Trimesh:
        """Raw mesh from an RGBA cutout (alpha = subject). Front +z, y up for TripoSG."""
