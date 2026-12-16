"""Contract v1 for the GLB `body` node's extras.plushee block.

Mirrors packages/plushee/src/contract/types.ts and parse.ts. Anchors are in mesh units,
y up, face toward +z, pivot at the feet centre (ADR 0001 + Revision 2026-12-10).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

Finite = Annotated[float, Field(allow_inf_nan=False)]
Vec3 = tuple[Finite, Finite, Finite]
HEX = r"^#[0-9a-f]{6}$"
MAX_GLB_BYTES = 1_000_000


class Anchor(BaseModel):
    pos: Vec3
    normal: Vec3


class EyeAnchor(Anchor):
    radius: float = Field(gt=0, allow_inf_nan=False)


class Palette(BaseModel):
    a: str = Field(pattern=HEX)
    b: str = Field(pattern=HEX)


class MascotMeta(BaseModel):
    contract: Literal[1] = 1
    name: str = Field(pattern=r"^[a-z0-9-]+$")
    palette: Palette
    height: float = Field(gt=0, allow_inf_nan=False)
    pivot: Vec3 = (0.0, 0.0, 0.0)
    eyes: tuple[EyeAnchor, EyeAnchor]
    mouth: Anchor
    cheeks: tuple[Anchor, Anchor] | None = None

    def extras(self) -> dict:
        return {"plushee": self.model_dump(mode="json", exclude_none=True)}


def hex_colour(rgb) -> str:
    r, g, b = (int(c) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"
