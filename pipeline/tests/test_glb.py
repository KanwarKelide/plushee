import io
import struct

import numpy as np
import pytest
import trimesh

from live_mascot_pipeline.glb import read_glb_json, write_glb


def _tetra():
    pos = np.array([[0, 0, 0.6], [-0.6, 0, -0.3], [0.6, 0, -0.3], [0, 2, 0]], np.float32)
    nrm = pos / np.linalg.norm(pos, axis=1, keepdims=True).clip(1e-9)
    uv = np.array([[0.5, 0], [0, 0], [1, 0], [0.5, 1]], np.float32)
    reg = np.array([0, 0, 1, 0], np.float32)
    faces = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]], np.int64)
    return pos, nrm, uv, reg, faces


def test_glb_structure_matches_contract():
    data = write_glb(*_tetra(), extras={"plushee": {"contract": 1}})
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert (magic, version, total) == (0x46546C67, 2, len(data))
    assert len(data) % 4 == 0
    g = read_glb_json(data)
    assert [n["name"] for n in g["nodes"]] == ["body"]
    assert g["nodes"][0]["extras"] == {"plushee": {"contract": 1}}
    prim = g["meshes"][0]["primitives"]
    assert len(prim) == 1 and "material" not in prim[0]
    assert set(prim[0]["attributes"]) == {"POSITION", "NORMAL", "TEXCOORD_0", "_REGION"}
    acc = g["accessors"]
    pos_acc = acc[prim[0]["attributes"]["POSITION"]]
    assert np.allclose(pos_acc["min"], [-0.6, 0.0, -0.3])
    assert np.allclose(pos_acc["max"], [0.6, 2.0, 0.6])
    assert acc[prim[0]["attributes"]["_REGION"]]["type"] == "SCALAR"
    assert acc[prim[0]["indices"]]["count"] == 12
    assert "extensionsRequired" not in g


def test_glb_loads_in_trimesh():
    data = write_glb(*_tetra(), extras={"plushee": {"contract": 1}})
    m = trimesh.load(io.BytesIO(data), file_type="glb", force="mesh")
    assert len(m.faces) == 4


def test_nan_in_extras_rejected():
    with pytest.raises(ValueError):
        write_glb(*_tetra(), extras={"plushee": {"height": float("nan")}})


@pytest.mark.parametrize("case", ["count", "index_high", "index_negative", "empty"])
def test_inconsistent_buffers_rejected(case):
    pos, nrm, uv, reg, faces = _tetra()
    if case == "count":
        uv = uv[:3]
    elif case == "index_high":
        faces = faces.copy()
        faces[0, 0] = 4
    elif case == "index_negative":
        faces = faces.copy()
        faces[0, 0] = -1
    else:
        faces = faces[:0]
    with pytest.raises(ValueError):
        write_glb(pos, nrm, uv, reg, faces, extras={})
