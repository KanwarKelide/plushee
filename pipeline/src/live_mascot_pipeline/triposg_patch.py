"""Take diso (CC BY-NC 4.0) out of TripoSG.

TripoSG's flash decoder extracts its surface with diso's DiffDMC. diso is non-commercial, so
the generator would carry a non-commercial dependency. We need no gradients through the
extraction, so scikit-image's marching cubes (BSD-3) does the same job: TripoSG's own
hierarchical decoder already uses it. The flash decoder only evaluates cells near the surface
and leaves the rest NaN; those cells are signed by connectivity before extraction.
"""

from __future__ import annotations

import os

import numpy as np

_IMPORT = "from diso import DiffDMC\n"
_HELPER_IMPORT = "from live_mascot_pipeline.triposg_patch import masked_marching_cubes\n"
_START = "        dmc = DiffDMC(dtype=torch.float32).to(grid_logits.device)"
_END = "        faces = faces.detach().cpu().numpy()[:, ::-1]"
_CALL = "        vertices, faces = masked_marching_cubes(grid_logits)\n"


def masked_marching_cubes(grid) -> tuple[np.ndarray, np.ndarray]:
    """Surface at level 0 of an occupancy-logit grid (positive inside, NaN = not evaluated).

    Returns vertices in grid-index units (float32) and outward-wound triangles, the same
    space DiffDMC(normalize=False) returned, so TripoSG's scaling line still applies.
    """
    from scipy import ndimage
    from skimage import measure

    if not isinstance(grid, np.ndarray):
        grid = grid.float().cpu().numpy()
    g = np.asarray(grid, dtype=np.float32)
    unknown = ~np.isfinite(g)
    # Unevaluated cells are all far from the surface. Those connected to the grid border are
    # outside; an enclosed pocket takes the majority sign of the evaluated cells around it (deep
    # interior -> inside, a sealed gap between limbs -> outside). With every cell signed, no
    # false surface forms.
    labels, count = ndimage.label(unknown)
    border = np.unique(np.concatenate([
        labels[0].ravel(), labels[-1].ravel(), labels[:, 0].ravel(), labels[:, -1].ravel(),
        labels[:, :, 0].ravel(), labels[:, :, -1].ravel(),
    ]))
    fill = np.full(count + 1, -1.0, np.float32)
    for k, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None or k in border:
            continue
        box = tuple(slice(max(s.start - 1, 0), s.stop + 1) for s in sl)
        comp = labels[box] == k
        ring = ndimage.binary_dilation(comp) & ~unknown[box]
        fill[k] = 1.0 if (g[box][ring] > 0).sum() * 2 > ring.sum() else -1.0
    g = np.where(unknown, fill[labels], g)
    del labels, unknown
    vertices, faces, _, _ = measure.marching_cubes(g, 0.0, method="lewiner")
    # Positive-inside logits wind skimage's triangles inward; flip them, as TripoSG did for DMC.
    return vertices.astype(np.float32), np.ascontiguousarray(faces[:, ::-1])


def patch_inference_utils(src: str) -> str:
    """Rewrite triposg/inference_utils.py (commit fc5c409) to use masked_marching_cubes."""
    lines = src.splitlines(keepends=True)
    starts = [i for i, ln in enumerate(lines) if ln.rstrip() == _START]
    ends = [i for i, ln in enumerate(lines) if ln.rstrip() == _END]
    if _IMPORT not in lines or len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise RuntimeError("TripoSG inference_utils.py is not the pinned version; patch it again")
    out = lines[: starts[0]] + [_CALL] + lines[ends[0] + 1 :]
    return "".join(out).replace(_IMPORT, _HELPER_IMPORT)


def apply(repo_dir: str) -> None:
    """Patch a TripoSG checkout in place. Idempotent."""
    path = os.path.join(repo_dir, "triposg", "inference_utils.py")
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if _HELPER_IMPORT in src:
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(patch_inference_utils(src))
