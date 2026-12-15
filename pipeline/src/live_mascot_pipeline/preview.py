"""Render a contract GLB on the CPU for picking templates (front, side, back)."""

from __future__ import annotations

import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .glb import read_glb_json

_DTYPES = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}


def _read(data: bytes) -> tuple[dict, dict[str, np.ndarray], np.ndarray]:
    g = read_glb_json(data)
    jlen = struct.unpack_from("<I", data, 12)[0]
    binary = data[20 + jlen + 8 :]
    prim = g["meshes"][g["nodes"][[n.get("name") for n in g["nodes"]].index("body")]["mesh"]][
        "primitives"][0]

    def acc(i: int) -> np.ndarray:
        a, v = g["accessors"][i], g["bufferViews"][g["accessors"][i]["bufferView"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        n = a["count"] * _WIDTH[a["type"]]
        arr = np.frombuffer(binary, _DTYPES[a["componentType"]], n, start)
        return arr.reshape(a["count"], -1) if _WIDTH[a["type"]] > 1 else arr

    attrs = {k: acc(i) for k, i in prim["attributes"].items()}
    body = next(n for n in g["nodes"] if n.get("name") == "body")
    return body["extras"]["plushee"], attrs, acc(prim["indices"]).reshape(-1, 3)


def _hex(h: str) -> np.ndarray:
    return np.array([int(h[i : i + 2], 16) for i in (1, 3, 5)], float)


def _view(meta, attrs, faces, yaw: float, size: int) -> np.ndarray:
    c, s = np.cos(yaw), np.sin(yaw)
    rot = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    v = attrs["POSITION"] @ rot.T
    n = attrs["NORMAL"] @ rot.T
    centre = np.array([0.0, meta["height"] / 2, 0.0])
    scale = 0.9 * size / max(meta["height"], float(np.ptp(v[:, 0])))
    px = np.stack([(v[:, 0] - centre[0]) * scale + size / 2,
                   size / 2 - (v[:, 1] - centre[1]) * scale], 1)
    light = np.array([0.3, 0.5, 0.8]) / np.linalg.norm([0.3, 0.5, 0.8])
    pal = np.stack([_hex(meta["palette"]["a"]), _hex(meta["palette"]["b"])])
    region = (attrs["_REGION"][faces].mean(axis=1) >= 0.5).astype(int)
    shade = 0.45 + 0.55 * np.clip(n[faces].mean(axis=1) @ light, 0, 1)
    img = np.full((size, size, 3), 40, np.uint8)
    for f in np.argsort(v[faces][:, :, 2].mean(axis=1)):  # painter: back to front
        col = (pal[region[f]] * shade[f]).clip(0, 255)
        cv2.fillConvexPoly(img, np.rint(px[faces[f]]).astype(np.int32), col.tolist(), cv2.LINE_AA)
    for feature, colour in (("eyes", (20, 20, 20)), ("mouth", (60, 20, 20))):
        items = meta[feature] if feature == "eyes" else [meta["mouth"]]
        for it in items:
            p = np.asarray(it["pos"]) @ rot.T
            if (np.asarray(it["normal"]) @ rot.T)[2] <= 0.1:
                continue  # facing away from this view
            r = max(2, int(it.get("radius", 0.03) * scale))
            ctr = (int((p[0] - centre[0]) * scale + size / 2),
                   int(size / 2 - (p[1] - centre[1]) * scale))
            cv2.circle(img, ctr, r, colour, -1, cv2.LINE_AA)
    return img


def render_views(glb: bytes, size: int = 256) -> Image.Image:
    meta, attrs, faces = _read(glb)
    views = [_view(meta, attrs, faces, yaw, size) for yaw in (0.0, np.pi / 2, np.pi)]
    return Image.fromarray(np.hstack(views))


def contact_sheet(paths: list[Path], size: int = 200) -> Image.Image:
    label_w = 160
    sheet = Image.new("RGB", (label_w + 3 * size, size * len(paths)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for row, p in enumerate(paths):
        sheet.paste(render_views(p.read_bytes(), size), (label_w, row * size))
        draw.text((8, row * size + 8), p.stem, fill=(235, 235, 235))
    return sheet
