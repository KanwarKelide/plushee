import numpy as np

from live_mascot_pipeline.prep import prep2d


def test_prep2d_on_grey_mascot(grey_mascot_rgb):
    p = prep2d(grey_mascot_rgb)
    assert p.rgba.shape == (256, 256, 4)
    assert np.array_equal(p.rgba[..., 3], p.alpha)
    assert len(p.eyes) == 2 and p.eyes[0].u < p.eyes[1].u
    assert set(np.unique(p.labels[p.alpha > 0])) == {0, 1}
    assert (p.labels[p.alpha == 0] == -1).all()
    x, y, w, h = p.bbox
    assert w > 100 and h > 100
    assert p.palette.shape == (2, 3)
