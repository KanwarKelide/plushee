import numpy as np
import pytest

from live_mascot_pipeline.triposg_patch import masked_marching_cubes, patch_inference_utils

# The two spots of TripoSG fc5c409 triposg/inference_utils.py the patch replaces, verbatim.
EXCERPT = '''from skimage import measure
from einops import repeat
from diso import DiffDMC
import torch.nn.functional as F

    try:
        print("final grids shape = ", grid_logits.shape)
        dmc = DiffDMC(dtype=torch.float32).to(grid_logits.device)
        sdf = -grid_logits / octree_resolution
        sdf = sdf.to(torch.float32).contiguous()
        vertices, faces = dmc(sdf, deform=None, return_quads=False, normalize=False)
        vertices = vertices.detach().cpu().numpy()
        faces = faces.detach().cpu().numpy()[:, ::-1]        
        vertices = vertices / (2 ** octree_depth) * bbox_size + bbox_min
'''


def test_patch_removes_diso_and_calls_the_helper():
    out = patch_inference_utils(EXCERPT)
    assert "diso" not in out and "DiffDMC" not in out
    assert "masked_marching_cubes(grid_logits)" in out
    assert "vertices = vertices / (2 ** octree_depth) * bbox_size + bbox_min" in out


def test_patch_refuses_unknown_source():
    with pytest.raises(RuntimeError, match="TripoSG"):
        patch_inference_utils("from diso import DiffDMC\n")


def _sphere_logits(n=64, r=20.0, shell=4.0):
    # Occupancy-logit convention: positive inside. Only a shell round the surface is
    # evaluated, the rest is NaN, as in TripoSG's flash decoder.
    i = np.indices((n, n, n), dtype=np.float32) - (n - 1) / 2
    d = np.sqrt((i**2).sum(0))
    g = (r - d).astype(np.float32)
    g[np.abs(g) > shell] = np.nan
    return g, r, (n - 1) / 2


def test_masked_marching_cubes_skips_unevaluated_cells():
    g, r, c = _sphere_logits()
    v, f = masked_marching_cubes(g)
    assert len(f) > 1000 and f.dtype.kind in "iu" and v.dtype == np.float32
    dist = np.linalg.norm(v - c, axis=1)
    assert np.abs(dist - r).max() < 0.6  # one surface, at the sphere, nothing at NaN borders
    # Outward winding, like the trimesh/cleanup convention expects.
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    assert (np.einsum("ij,ij->i", n, tri.mean(1) - c) > 0).mean() > 0.99


def test_masked_marching_cubes_accepts_torch_like_input():
    class FakeTensor:
        def __init__(self, a):
            self.a = a

        def float(self):
            return self

        def cpu(self):
            return self

        def numpy(self):
            return self.a

    g, _, _ = _sphere_logits(n=32, r=10.0)
    v, f = masked_marching_cubes(FakeTensor(g))
    assert len(f) > 100


def test_enclosed_pocket_outside_the_body_stays_outside():
    # An unevaluated pocket sealed inside the evaluated outside region (between touching limbs,
    # say) must take its neighbours' sign: no second shell around it.
    n = 64
    i = np.indices((n, n, n), dtype=np.float32) - (n - 1) / 2
    g = (12.0 - np.sqrt((i**2).sum(0))).astype(np.float32)  # sphere r=12, evaluated everywhere
    pocket = np.sqrt(((i - np.array([0, 0, 22.0])[:, None, None, None]) ** 2).sum(0)) < 4
    g[pocket] = np.nan
    v, _ = masked_marching_cubes(g)
    c = (n - 1) / 2
    assert np.abs(np.linalg.norm(v - c, axis=1) - 12.0).max() < 0.6


def test_enclosed_pocket_inside_the_body_stays_inside():
    n = 64
    i = np.indices((n, n, n), dtype=np.float32) - (n - 1) / 2
    d = np.sqrt((i**2).sum(0))
    g = (20.0 - d).astype(np.float32)
    g[d < 8] = np.nan  # deep interior not evaluated
    v, _ = masked_marching_cubes(g)
    assert np.abs(np.linalg.norm(v - (n - 1) / 2, axis=1) - 20.0).max() < 0.6
