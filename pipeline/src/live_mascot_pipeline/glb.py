"""ExportGLB stage: write a contract-v1 GLB with no dependencies beyond numpy.

One scene, one node named "body" (carrying extras), one mesh with one triangle primitive:
POSITION, NORMAL, TEXCOORD_0, _REGION (float32 SCALAR) and uint32 indices. No material.
"""

from __future__ import annotations

import json
import struct

import numpy as np

_FLOAT, _UINT = 5126, 5125
_ARRAY, _ELEMENTS = 34962, 34963
_GLB_MAGIC, _JSON, _BIN = 0x46546C67, 0x4E4F534A, 0x004E4942


def write_glb(
    positions: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    regions: np.ndarray,
    faces: np.ndarray,
    extras: dict,
) -> bytes:
    pos = np.ascontiguousarray(positions, np.float32).reshape(-1, 3)
    nrm = np.ascontiguousarray(normals, np.float32).reshape(-1, 3)
    tex = np.ascontiguousarray(uvs, np.float32).reshape(-1, 2)
    reg = np.ascontiguousarray(regions, np.float32).reshape(-1)
    idx = np.asarray(faces).reshape(-1)
    n = len(pos)
    if n == 0 or idx.size == 0 or idx.size % 3:
        raise ValueError("GLB needs vertices and whole triangles")
    if not len(nrm) == len(tex) == len(reg) == n:
        raise ValueError("attribute counts differ")
    if not np.issubdtype(idx.dtype, np.integer) or idx.min() < 0 or idx.max() >= n:
        raise ValueError("face indices out of range")
    blobs = [
        (pos, "VEC3", _FLOAT, _ARRAY),
        (nrm, "VEC3", _FLOAT, _ARRAY),
        (tex, "VEC2", _FLOAT, _ARRAY),
        (reg, "SCALAR", _FLOAT, _ARRAY),
        (np.ascontiguousarray(idx, np.uint32), "SCALAR", _UINT, _ELEMENTS),
    ]
    views, accessors, chunks, offset = [], [], [], 0
    for i, (arr, typ, ctype, target) in enumerate(blobs):
        data = arr.tobytes()  # float32 / uint32: always a multiple of 4 bytes
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        count = int(arr.shape[0]) if arr.ndim == 2 else int(arr.size)
        acc = {"bufferView": i, "componentType": ctype, "count": count, "type": typ}
        if i == 0:
            acc["min"] = [float(x) for x in pos.min(axis=0)]
            acc["max"] = [float(x) for x in pos.max(axis=0)]
        accessors.append(acc)
        chunks.append(data)
        offset += len(data)
    binary = b"".join(chunks)
    gltf = {
        "asset": {"version": "2.0", "generator": "live-mascot-pipeline"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "body", "mesh": 0, "extras": extras}],
        "meshes": [{
            "name": "body",
            "primitives": [{
                "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, "_REGION": 3},
                "indices": 4,
                "mode": 4,
            }],
        }],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(binary)}],
    }
    js = json.dumps(gltf, separators=(",", ":"), allow_nan=False).encode("utf-8")
    js += b" " * (-len(js) % 4)
    binary += b"\0" * (-len(binary) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    return b"".join([
        struct.pack("<III", _GLB_MAGIC, 2, total),
        struct.pack("<II", len(js), _JSON), js,
        struct.pack("<II", len(binary), _BIN), binary,
    ])


def read_glb_json(data: bytes) -> dict:
    """Return the JSON chunk of a GLB (for tests and the preview tool)."""
    magic, _, _ = struct.unpack_from("<III", data, 0)
    if magic != _GLB_MAGIC:
        raise ValueError("not a GLB")
    length, kind = struct.unpack_from("<II", data, 12)
    if kind != _JSON:
        raise ValueError("first chunk is not JSON")
    return json.loads(data[20 : 20 + length])
