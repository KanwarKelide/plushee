import numpy as np
import pytest
import trimesh

from live_mascot_pipeline.anchors import AXES, anchors_from_uv


@pytest.fixture
def sphere():
    return trimesh.creation.uv_sphere(radius=1.0, count=[48, 48])


def test_centre_hits_front(sphere):
    ((pos, normal),) = anchors_from_uv(sphere, [(0.5, 0.5)], front="+z")
    assert np.allclose(pos, [0, 0, 1], atol=0.03)
    assert np.allclose(normal, [0, 0, 1], atol=0.1)


def test_left_of_centre(sphere):
    ((pos, _),) = anchors_from_uv(sphere, [(0.25, 0.5)], front="+z")
    assert abs(pos[0] + 0.5) < 0.03
    assert abs(pos[2] - np.sqrt(0.75)) < 0.03


def test_other_front_axis(sphere):
    ((pos, _),) = anchors_from_uv(sphere, [(0.5, 0.5)], front="-x")
    assert np.allclose(pos, [-1, 0, 0], atol=0.03)


def test_miss_raises(sphere):
    with pytest.raises(ValueError, match="miss"):
        anchors_from_uv(sphere, [(0.01, 0.01)], front="+z")


def test_axes_table():
    assert set(AXES) == {"+x", "-x", "+z", "-z"}


def test_normal_flipped_toward_camera_on_inverted_mesh():
    mesh = trimesh.creation.icosphere(subdivisions=3, radius=1.0)
    mesh.invert()
    assert mesh.face_normals[0] @ mesh.vertices[mesh.faces[0]].mean(0) < 0  # inward
    ((_, normal),) = anchors_from_uv(mesh, [(0.5, 0.5)], front="+z")
    assert normal @ np.array([0.0, 0.0, 1.0]) > 0.5
