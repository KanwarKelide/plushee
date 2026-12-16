import numpy as np
import trimesh

from live_mascot_pipeline.eyes import Eye
from live_mascot_pipeline.face import face_anchors


def test_face_anchors_on_sphere():
    m = trimesh.creation.icosphere(subdivisions=5, radius=1.0)
    m.apply_translation((0, 1, 0))
    eyes = [Eye(u=0.35, v=0.4, radius=0.05), Eye(u=0.65, v=0.4, radius=0.05)]
    (le, re), mouth, cheeks = face_anchors(m, eyes, (0, 0, 100, 100))
    assert le.pos[0] < 0 < re.pos[0]
    assert le.pos[2] > 0.7 and re.pos[2] > 0.7
    assert abs(le.radius - 0.1) < 1e-6  # 0.05 x mesh width 2
    assert np.dot(le.normal, (0, 0, 1)) > 0.7
    assert abs((le.pos[1] - mouth.pos[1]) - 0.1) < 0.01  # 1.0 eye radius below
    assert abs(mouth.pos[0]) < 0.01
    assert cheeks is not None
    assert cheeks[0].pos[0] < le.pos[0] and cheeks[1].pos[0] > re.pos[0]
    assert abs(cheeks[0].pos[1] - mouth.pos[1]) < 0.01


def test_anchor_normals_ignore_a_dent_under_the_eye():
    # Spike meshes carry shallow dents where the source eyes were; the face must not tilt.
    m = trimesh.creation.icosphere(subdivisions=5, radius=1.0)
    m.apply_translation((0, 1, 0))
    eye_pt = np.array([-0.35, 1.2, 0.0])
    # dent centre 0.05 off the eye ray, so the ray lands on its slope
    eye_pt[2] = np.sqrt(1 - 0.35**2 - 0.2**2)
    d = np.linalg.norm(m.vertices - eye_pt, axis=1)
    radial = (m.vertices - (0, 1, 0)) / np.linalg.norm(m.vertices - (0, 1, 0), axis=1)[:, None]
    v = m.vertices.copy()
    v[d < 0.08] -= radial[d < 0.08] * 0.04 * (1 - d[d < 0.08] / 0.08)[:, None]  # a dent
    m = trimesh.Trimesh(v, m.faces, process=False)
    eyes = [Eye(u=0.35, v=0.4, radius=0.05), Eye(u=0.65, v=0.4, radius=0.05)]
    (le, re), mouth, _ = face_anchors(m, eyes, (0, 0, 100, 100))
    for a in (le, re, mouth):
        expected = np.asarray(a.pos) - (0, 1, 0)
        expected /= np.linalg.norm(expected)
        assert np.dot(a.normal, expected) > np.cos(np.radians(12))


def test_eye_radii_are_symmetric():
    # Mascots are symmetric, and the runtime sizes mouth and cheeks from eyes[0].radius.
    m = trimesh.creation.icosphere(subdivisions=5, radius=1.0)
    m.apply_translation((0, 1, 0))
    eyes = [Eye(u=0.35, v=0.4, radius=0.04), Eye(u=0.65, v=0.4, radius=0.06)]
    (le, re), _, _ = face_anchors(m, eyes, (0, 0, 100, 100))
    assert le.radius == re.radius
    assert abs(le.radius - 0.1) < 1e-6  # mean 0.05 x mesh width 2
