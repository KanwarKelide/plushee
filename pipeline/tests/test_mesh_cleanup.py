import numpy as np
import pytest
import trimesh

from live_mascot_pipeline.mesh_cleanup import clean_mesh


def _blob_with_speck() -> trimesh.Trimesh:
    body = trimesh.creation.icosphere(subdivisions=5, radius=1.0)  # 20480 faces
    speck = trimesh.creation.box(extents=(0.05, 0.05, 0.05))
    speck.apply_translation((3, 0, 0))
    return trimesh.util.concatenate([body, speck])


def _outward(m: trimesh.Trimesh) -> bool:
    c = m.vertices.mean(axis=0)
    return float(((m.vertices - c) * m.vertex_normals).sum(axis=1).mean()) > 0


def test_cleanup_keeps_body_decimates_and_normalises():
    m = clean_mesh(_blob_with_speck(), max_faces=5000)
    assert len(m.faces) <= 5000
    assert len(m.split(only_watertight=False)) == 1
    lo, hi = m.bounds
    assert abs(lo[1]) < 1e-6  # feet on y = 0
    assert abs(lo[0] + hi[0]) < 1e-6 and abs(lo[2] + hi[2]) < 1e-6  # x, z centred
    assert _outward(m)


def test_inverted_winding_is_fixed():
    src = trimesh.creation.icosphere(subdivisions=3)
    src.invert()
    assert _outward(clean_mesh(src))


_AXES = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "-z": (0, 0, -1)}


@pytest.mark.parametrize("front", sorted(_AXES))
def test_front_axis_rotated_to_plus_z(front):
    # A marker bump on the given front axis must end up facing +z.
    src = trimesh.creation.icosphere(subdivisions=4)
    axis = np.array(_AXES[front], float)
    v = src.vertices.copy()
    near = v @ axis > 0.9
    v[near] *= 1.3  # bump: radius 1.3 instead of 1
    src = trimesh.Trimesh(v, src.faces, process=False)
    m = clean_mesh(src, front=front)
    centre = m.vertices.mean(axis=0)
    tip = m.vertices[np.argmax(np.linalg.norm(m.vertices - centre, axis=1))] - centre
    tip /= np.linalg.norm(tip)
    assert tip[2] > 0.95, tip


def test_empty_mesh_raises():
    with pytest.raises(ValueError, match="no faces"):
        clean_mesh(trimesh.Trimesh())


def test_unwelded_mesh_is_not_reduced_to_one_face():
    # Separate vertices per face (as some exporters write): no shared edges until welded.
    src = trimesh.creation.icosphere(subdivisions=3)
    tris = src.vertices[src.faces].reshape(-1, 3)
    unwelded = trimesh.Trimesh(tris, np.arange(len(tris)).reshape(-1, 3), process=False)
    assert len(unwelded.vertices) == 3 * len(src.faces)
    assert len(clean_mesh(unwelded).faces) == len(src.faces)
