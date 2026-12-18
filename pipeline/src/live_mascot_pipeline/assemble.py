"""Compose the CPU stages: Prep2D output + raw mesh -> contract-v1 GLB bytes."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import trimesh

from .contract import MascotMeta, Palette, hex_colour
from .face import face_anchors
from .glb import write_glb
from .mesh_cleanup import clean_mesh
from .prep import Prep
from .region_uv import cylindrical_uv, vertex_regions


@dataclass(frozen=True)
class Assembled:
    glb: bytes
    meta: MascotMeta
    report: dict


def _lab(rgb: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(np.asarray(rgb, np.uint8).reshape(1, -1, 3).astype(np.float32) / 255.0,
                       cv2.COLOR_RGB2Lab)[0]
    lab[:, 0] *= 0.5  # measured colours are shaded: lightness counts half
    return lab


def _hex_rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def match_regions(measured: np.ndarray, designed: Palette) -> bool:
    """True if region labels must be swapped so label 0 is the designed colour a.

    Labels come from `two_colour_palette`, where 0 is the larger cluster. The designed palette
    says a = body, b = secondary, and the body is not always the larger area (a penguin's belly).
    Both pairings are scored by total CIELAB distance, lightness at half weight.
    """
    m = _lab(measured)
    d = _lab(np.array([_hex_rgb(designed.a), _hex_rgb(designed.b)]))
    keep = np.linalg.norm(m[0] - d[0]) + np.linalg.norm(m[1] - d[1])
    swap = np.linalg.norm(m[0] - d[1]) + np.linalg.norm(m[1] - d[0])
    return bool(swap < keep)


def assemble(
    prep: Prep,
    raw_mesh: trimesh.Trimesh,
    name: str,
    palette: Palette | None = None,
    max_faces: int = 20_000,
    front: str = "+z",
    wrap: bool = False,
) -> Assembled:
    mesh = clean_mesh(raw_mesh, max_faces=max_faces, front=front)
    labels = prep.labels
    if palette is not None and match_regions(prep.palette, palette):
        # Swap in the image, before projection: vertex_regions paints back and hidden faces 0,
        # which must mean the designed body colour, not the larger front cluster.
        labels = np.where(labels >= 0, 1 - labels, labels).astype(labels.dtype)
    regions = vertex_regions(mesh, labels, prep.bbox, wrap=wrap)
    height = float(mesh.bounds[1, 1] - mesh.bounds[0, 1])
    uv, faces, src = cylindrical_uv(mesh.vertices, mesh.faces, height)
    eyes, mouth, cheeks = face_anchors(mesh, prep.eyes, prep.bbox)
    meta = MascotMeta(
        name=name,
        palette=palette
        or Palette(a=hex_colour(prep.palette[0]), b=hex_colour(prep.palette[1])),
        height=height,
        eyes=(eyes[0], eyes[1]),
        mouth=mouth,
        cheeks=(cheeks[0], cheeks[1]) if cheeks else None,
    )
    glb = write_glb(
        mesh.vertices[src], mesh.vertex_normals[src], uv, regions[src], faces, meta.extras()
    )
    report = {
        "name": name,
        "faces": int(len(faces)),
        "vertices": int(len(src)),
        "bytes": len(glb),
        "height": round(height, 4),
        "region_b_share": round(float(np.mean(regions)), 4),
        "cheeks": cheeks is not None,
    }
    return Assembled(glb, meta, report)
