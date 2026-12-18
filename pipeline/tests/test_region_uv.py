import numpy as np
import trimesh

from live_mascot_pipeline.region_uv import _drop_specks, cylindrical_uv, vertex_regions


def _sphere() -> trimesh.Trimesh:
    m = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    m.apply_translation((0, 1, 0))  # feet on y = 0, height 2
    return m


def test_regions_follow_front_image_and_back_is_a():
    m = _sphere()
    labels = np.zeros((100, 100), np.int8)
    labels[:, :50] = 1  # viewer's left half is colour b
    reg = vertex_regions(m, labels, (0, 0, 100, 100))
    v, n = m.vertices, m.vertex_normals
    front_left = (n[:, 2] > 0.5) & (v[:, 0] < -0.3)
    front_right = (n[:, 2] > 0.5) & (v[:, 0] > 0.3)
    back = n[:, 2] < -0.1
    assert reg[front_left].mean() > 0.95
    assert reg[front_right].mean() < 0.05
    assert reg[back].max() == 0.0
    assert reg.dtype == np.float32


def test_unlabelled_pixels_take_nearest_label():
    m = _sphere()
    labels = np.full((100, 100), -1, np.int8)
    labels[40:60, 40:60] = 1  # only a small labelled patch; the rest is "background"
    reg = vertex_regions(m, labels, (0, 0, 100, 100))
    assert reg[m.vertex_normals[:, 2] > 0.5].mean() > 0.95


def test_cylindrical_uv_seam_at_back_and_no_wrapped_faces():
    m = _sphere()
    uv, faces, src = cylindrical_uv(m.vertices, m.faces, height=2.0)
    k = round(2 * np.pi * np.hypot(m.vertices[:, 0], m.vertices[:, 2]).mean() / 2.0)
    fu = uv[faces, 0]
    # Pole vertices sit on the y axis, where the angle is undefined: they are split per face
    # (see the pole test), so no face is stretched, poles included.
    assert (fu.max(axis=1) - fu.min(axis=1)).max() <= k / 2
    front = np.argmin(np.linalg.norm(m.vertices - np.array([0, 1, 1]), axis=1))
    assert abs(uv[front, 0] - k / 2) < 0.05  # front is mid-texture, seam at the back
    assert uv[:, 1].min() >= 0 and uv[:, 1].max() <= 1.0 + 1e-6
    n = len(m.vertices)
    assert len(src) > n  # seam vertices were duplicated
    copies = np.arange(n, len(src))
    seam = copies[np.hypot(m.vertices[src[copies], 0], m.vertices[src[copies], 2]) > 1e-6]
    assert np.allclose(uv[seam, 0], uv[src[seam], 0] + k)  # each copy sits one wrap further on
    assert np.allclose(uv[copies, 1], uv[src[copies], 1])
    assert faces.shape == m.faces.shape


def test_front_facing_vertices_hidden_from_the_front_are_a():
    # A small sphere in front of a big one (a snout before a face): the patch of the big sphere
    # behind it faces +z but is hidden, so it must not take the image label.
    big = _sphere()
    small = trimesh.creation.icosphere(subdivisions=3, radius=0.3)
    small.apply_translation((0, 1, 1.5))
    m = trimesh.util.concatenate([big, small])
    labels = np.ones((100, 100), np.int8)  # the image says colour b everywhere
    reg = vertex_regions(m, labels, (0, 0, 100, 100))
    nb = len(big.vertices)
    v, n = m.vertices[:nb], m.vertex_normals[:nb]
    hidden = (n[:, 2] > 0.9) & (np.hypot(v[:, 0], v[:, 1] - 1) < 0.2)
    visible = (n[:, 2] > 0.3) & (np.abs(v[:, 0]) > 0.5)
    assert hidden.sum() > 5 and visible.sum() > 50
    assert reg[:nb][hidden].max() == 0.0
    assert reg[:nb][visible].min() == 1.0
    assert reg[nb:][m.vertex_normals[nb:, 2] > 0.3].min() == 1.0  # the small sphere is seen


def test_pole_vertex_takes_the_mean_u_of_each_face():
    m = _sphere()
    uv, faces, src = cylindrical_uv(m.vertices, m.faces, height=2.0)
    on_axis = np.hypot(m.vertices[src, 0], m.vertices[src, 2]) < 1e-6
    pole_faces = np.nonzero(on_axis[faces].any(axis=1))[0]
    assert len(pole_faces) >= 10  # a fan round each pole
    corners = faces[pole_faces][on_axis[faces[pole_faces]]]
    assert len(set(corners.tolist())) == len(pole_faces)  # its own copy in every face
    for fi in pole_faces:
        pole = on_axis[faces[fi]]
        assert np.isclose(uv[faces[fi][pole], 0], uv[faces[fi][~pole], 0].mean()).all()


def _disc(rim_label: int, top_cream: bool = False) -> np.ndarray:
    yy, xx = np.mgrid[0:400, 0:400]
    r = np.hypot(xx - 200, yy - 200)
    labels = np.full((400, 400), -1, np.int8)
    labels[r < 190] = 0
    labels[(r >= 187) & (r < 190)] = rim_label  # 3-px rim along the alpha edge
    if top_cream:
        labels[(r < 190) & (yy < 120)] = 1
    return labels


def test_lit_rim_on_a_body_coloured_disc_is_dropped():
    m = _sphere()
    reg = vertex_regions(m, _disc(1), (10, 10, 380, 380))
    assert reg.max() == 0.0


def test_cream_cap_touching_the_outline_is_kept():
    m = _sphere()
    reg = vertex_regions(m, _disc(1, top_cream=True), (10, 10, 380, 380))
    top = (m.vertices[:, 1] > 1.6) & (m.vertex_normals[:, 2] > 0.3)
    assert top.any() and reg[top].mean() > 0.9
    low = (m.vertices[:, 1] < 1.0) & (m.vertex_normals[:, 2] > 0.3)
    assert reg[low].max() == 0.0


def test_wrap_takes_a_hat_round_the_back_but_not_a_belly():
    m = _sphere()
    labels = np.zeros((100, 100), np.int8)
    labels[:25] = 1  # hat: reaches both sides
    labels[50:80, 35:65] = 1  # belly: surrounded by body
    back = m.vertex_normals[:, 2] < -0.3
    hat, belly = m.vertices[:, 1] > 1.6, np.abs(m.vertices[:, 1] - 0.7) < 0.2
    plain = vertex_regions(m, labels, (0, 0, 100, 100))
    wrapped = vertex_regions(m, labels, (0, 0, 100, 100), wrap=True)
    assert plain[back].max() == 0.0
    assert wrapped[back & hat].min() == 1.0
    assert wrapped[back & belly].max() == 0.0
    front = m.vertex_normals[:, 2] >= 0.0
    assert np.array_equal(plain[front], wrapped[front])


def test_wrap_leaves_a_hanging_scarf_tail_on_the_front():
    m = _sphere()
    labels = np.zeros((100, 100), np.int8)
    labels[30:40] = 1
    labels[40:75, 45:60] = 1  # tail, joined to the scarf
    reg = vertex_regions(m, labels, (0, 0, 100, 100), wrap=True)
    back = m.vertex_normals[:, 2] < -0.3
    assert reg[back & (np.abs(m.vertices[:, 1] - 1.3) < 0.05)].min() == 1.0
    assert reg[back & (np.abs(m.vertices[:, 1] - 0.8) < 0.2)].max() == 0.0


def test_wrap_cleans_flecks_but_keeps_buttons():
    m = _sphere()
    labels = np.zeros((400, 400), np.int8)
    labels[100:104, 100:300] = 1  # a crease line
    labels[200:240, 180:220] = 1  # a button, 1% of the box
    reg = vertex_regions(m, labels, (0, 0, 400, 400), wrap=True)
    v, front = m.vertices, m.vertex_normals[:, 2] > 0.3
    assert reg[front & (v[:, 1] > 1.3)].max() == 0.0
    assert reg[front & (np.hypot(v[:, 0], v[:, 1] - 0.9) < 0.07)].min() == 1.0


def test_wrap_keeps_a_small_hand_beyond_its_cuff():
    labels = np.full((400, 400), -1, np.int8)
    labels[100:300, 100:300] = 0
    labels[180:230, 60:100] = 1  # cuff
    labels[180:230, 45:60] = 0  # hand: small, but on the outline
    labels[110:170, 140:260] = 1
    labels[135:145, 180:210] = 0  # crease inside colour b
    out = _drop_specks(labels, (45, 100, 255, 200))
    assert (out[185:225, 46:56] == 0).all()
    assert (out[135:145, 180:210] == 1).all()
