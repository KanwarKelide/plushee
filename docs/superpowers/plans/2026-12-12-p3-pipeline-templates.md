# Plan 3: Generation pipeline completion + templates — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn a generated reference image plus a raw TripoSG mesh into a contract-v1 GLB, generate 12 templates on Kaggle with it, and ship them in `templates/` with an `index.json`, CI validation and a licence gate.

**Architecture:** The CPU stages ADR 0001 names live in the `pipeline/` uv package as pure functions: `Prep2D → MeshCleanup → RegionAndUV → EyeAnchors (face) → ExportGLB`, composed by `assemble()`. GPU stages (`TextToImage` = FLUX.2 klein 4B, `ShapeFromImage` = TripoSG) are thin wrappers in `gpu.py`, used only by the Kaggle batch notebook. The last stage, `finalize()`, runs `gltf-transform optimize --compress false` and then the canonical TypeScript validator from `packages/live-mascot`. The maintainer picks one seed per subject, and `pick` finalises it into `templates/`.

**Tech Stack:** Python 3.10+ (uv, Ruff, pytest, Pydantic v2, numpy, OpenCV, trimesh, scipy, fast-simplification), Node 22 + pnpm 11 (`@gltf-transform/cli@4.5.1`, the `live-mascot` validator), Kaggle T4 (diffusers 0.42.1, TripoSG at commit `fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c`), GitHub Actions.

---

## Inputs this plan is built on (all verified 2026-12-11/12)

- **Spike gate passed** (`docs/spikes/2026-12-spike-results.json`, hub decisions log 2026-12-12):
  - FLUX.2 klein 4B, fp16, CPU offload, 4 steps, guidance 1.0: ~25 s per 1024² image on a T4, 8.4 GB peak.
  - Z-Image-Turbo: NaN in fp16 on the T4. Not used.
  - TripoSG: 5/5 recognisable, largest component share ≥ 0.977, ~87–106 s per mesh, 6.3 GB peak, raw output 1.0–2.1 M faces, height ≈ 1.87 units, **front = +z**, y up.
  - Eye anchors: 5/5 on the face with `anchors_from_uv(..., front="+z")`.
- **Defects seen in the spike, fixed here:**
  - The source eyes leave shallow dents in the mesh. `inpaint_marks` leaves the white eye highlight and a dark rim, and TripoSG reads them as geometry (Task 2).
  - Thin floor slivers survive the matte and become plates under the feet (Task 1).
- **Runtime contract (branch `feat/runtime`, `packages/live-mascot/src/contract/types.ts`, ADR 0001 Revision):**
  - `extras.liveMascot` on the node named `body`, which holds the only mesh with exactly one primitive.
  - Attributes `POSITION`, `NORMAL`, `TEXCOORD_0`, `_REGION` (`SCALAR`, 0 = colour a, 1 = colour b).
  - No materials, no `extensionsRequired`, ≤ 1,000,000 bytes.
  - Palette `#rrggbb`; `height > 0`; `pivot` `[x,y,z]`; two eyes `{pos, normal, radius}`; `mouth {pos, normal}`; optional `cheeks` (two anchors).
- **Runtime conventions the asset must follow (`engine.ts`, `placeholder.ts`):**
  - y up, face toward +z, `pivot = [0,0,0]` at the feet centre.
  - The runtime scales the body so `height` maps to 2 and subtracts `pivot`. Anchors are in the same units as the mesh.
  - The placeholder's face proportions (height 2): eye radius 0.15; mouth 0.15 below the eye centres (**1.0 eye radius**); cheeks 0.21 outward from the eyes (**1.4 eye radii**) at mouth height.
  - Textures use `RepeatWrapping`, so a UV `u` that runs past 1 tiles seamlessly.
- **`gltf-transform optimize` 4.5.1 with `--compress false --texture-compress false --simplify false`** keeps the `body` node, its `extras.liveMascot` and all four attributes on a material-free GLB. Checked locally on 2026-12-12 with a tetrahedron fixture. Task 10 re-checks this on a real asset through the validator.
- **fast-simplification 0.2.0** is MIT and exposes `simplify(points, triangles, target_count=N)`. TripoSG's own `simplify_mesh` uses pymeshlab (GPL-3), so this plan does not use it.

## Decisions taken in this plan

1. **Finalize runs on the laptop, not on Kaggle.** ADR 0001 allows installing Node in the notebook. But the validator is the unpublished `live-mascot` package on `feat/runtime`, so the notebook stops at `ExportGLB`, and `pick` (Task 13) runs `optimize → validate` locally. CI validates every file in `templates/` again. The ADR's final sequence, `ExportGLB → gltf-transform → validate`, still holds for every shipped file.
2. **The template palette is designed, not measured.** k-means colours from a lit render come out shaded (for example `#e2caae` for cream). The measured palette only decides which pixels are region a or b. `templates/catalogue.json` holds clean hex colours, and they go into the GLB and `index.json`.
3. **UV wraps are a whole number** `k = max(1, round(2π·mean_radius / height))`, so the fuzz texture has the same density around the body as up it, and the seam at −z tiles exactly.
4. **Mouth and cheeks are derived from the eyes** using the placeholder's proportions above. No new detector.
5. **Batch notebook output keeps the raw inputs** (reference PNG, prep PNG/JSON, mesh decimated to 100k faces) beside each assembled GLB. CPU stages can then be re-run on the laptop without GPU time.

## File structure

| Path | Responsibility | Task |
|---|---|---|
| `pipeline/src/live_mascot_pipeline/matte.py` | modify: drop thin floor slivers in the bottom band | 1 |
| `pipeline/src/live_mascot_pipeline/eyes.py` | modify: `inpaint_marks` fills mark interiors and scales dilation | 2 |
| `pipeline/src/live_mascot_pipeline/contract.py` | Pydantic mirror of contract v1 + `hex_colour` | 3 |
| `pipeline/src/live_mascot_pipeline/prep.py` | `Prep2D` stage: matte, eyes, inpaint, palette, bbox | 4 |
| `pipeline/src/live_mascot_pipeline/mesh_cleanup.py` | `MeshCleanup`: largest component, decimate, smooth, orient, normalise | 5 |
| `pipeline/src/live_mascot_pipeline/region_uv.py` | `RegionAndUV`: front-projected `_REGION`, cylindrical UV with the seam at −z | 6 |
| `pipeline/src/live_mascot_pipeline/face.py` | `EyeAnchors`: eyes, mouth, cheeks on the mesh | 7 |
| `pipeline/src/live_mascot_pipeline/glb.py` | `ExportGLB`: dependency-free GLB writer + reader for tests | 8 |
| `pipeline/src/live_mascot_pipeline/assemble.py` | composes the CPU stages into one contract GLB | 9 |
| `pipeline/src/live_mascot_pipeline/finalize.py` | `gltf-transform optimize` + TS validator | 10 |
| `pipeline/src/live_mascot_pipeline/stages.py` | `TextToImage` / `ShapeFromImage` protocols | 11 |
| `pipeline/src/live_mascot_pipeline/gpu.py` | klein + TripoSG wrappers (Kaggle only, lazy imports) | 11 |
| `pipeline/src/live_mascot_pipeline/preview.py` | CPU render of a contract GLB for picking (regions + eyes) | 12 |
| `pipeline/src/live_mascot_pipeline/templates.py` | catalogue + index models, `pick`, `check_templates` | 13 |
| `pipeline/src/live_mascot_pipeline/licenses.py` | licence allowlist checker | 15 |
| `pipeline/src/live_mascot_pipeline/cli.py` | modify: `assemble`, `preview`, `pick`, `check-templates`, `check-licenses` | 9, 12, 13, 15 |
| `templates/catalogue.json` | the 12 subjects: prompt words, palette, tags, description | 13 |
| `notebooks/kaggle/batch/batch.py` | Kaggle batch: generate → prep → shape → assemble | 14 |
| `scripts/kaggle_prepare.py` | modify: `--kernel spike|batch`, bundle the catalogue | 14 |
| `templates/*.glb`, `templates/index.json` | the shipped templates | 16 |
| `examples/vite-react/src/main.tsx`, `examples/vite-react/package.json` | modify: `?name=` loads a template | 17 |
| `.github/workflows/ci.yml` | runtime, pipeline, templates, licences | 18 |
| `LICENSES.md` | every model weight and dependency with its licence | 15 |

---

### Task 0: Branch that has both the pipeline and the runtime

The pipeline is on `feat/generation-spike` and the validator on `feat/runtime`. Both branch from `main` at `ce8f18c` and share no files (checked 2026-12-12), so a rebase is clean.

**Files:** Modify: `.gitignore`

- [ ] **Step 1: Create the branch and rebase onto the runtime**

```bash
cd D:/live-mascot-agent
git status --short            # expected: empty
git checkout -b feat/pipeline-templates feat/generation-spike
git rebase feat/runtime
git log --oneline -3
```
Expected: rebase completes with no conflicts; HEAD is the latest spike commit on top of `feat/runtime`'s commits.

- [ ] **Step 2: Ignore every spike output folder**

In `.gitignore`, replace the line `spike-out/` with:
```
spike-out*/
batch-out*/
examples/vite-react/public/mascots/
```

- [ ] **Step 3: Install dependencies and confirm both test suites pass**

```bash
pnpm install
pnpm --filter live-mascot build
pnpm -r test
cd pipeline && uv run pytest -q && cd ..
```
Expected: the runtime reports 134 tests passed; the pipeline reports 27 passed.

- [ ] **Step 4: Commit**

```bash
git add .gitignore
git commit -m "chore: ignore spike and batch outputs and example mascots"
```

---

### Task 1: Matte drops thin floor slivers

The spike's cutouts kept thin light slivers of floor touching the feet. TripoSG turned them into flat plates. A morphological opening in the bottom 15% of the subject removes anything thinner than ~1.2% of the image (13 px at 1024²). It is limited to the bottom band so thin parts higher up, like a robot's antenna stem, survive.

**Files:**
- Modify: `pipeline/src/live_mascot_pipeline/matte.py`
- Test: `pipeline/tests/test_matte.py`

- [ ] **Step 1: Write the failing tests** (add `import cv2` to the imports at the top of `pipeline/tests/test_matte.py`, then append)

```python
def test_floor_sliver_at_feet_is_dropped(grey_mascot_rgb):
    img = grey_mascot_rgb.copy()
    # 2 px light strip touching the bottom of the body (body bottom is y=209 at size 256)
    cv2.rectangle(img, (40, 208), (200, 209), (240, 240, 240), -1)
    alpha = flood_matte(img)
    assert alpha[209, 45] == 0
    assert alpha[150, 128] == 255


def test_thin_part_high_up_is_kept(grey_mascot_rgb):
    img = grey_mascot_rgb.copy()
    cv2.line(img, (128, 20), (128, 50), (255, 148, 102), 2)  # antenna stem above the head
    alpha = flood_matte(img)
    assert alpha[30, 128] == 255
```

- [ ] **Step 2: Run them to see the sliver test fail**

Run: `cd pipeline && uv run pytest tests/test_matte.py -q`
Expected: `test_floor_sliver_at_feet_is_dropped` FAILS (`alpha[209, 45] == 255`); `test_thin_part_high_up_is_kept` passes.

- [ ] **Step 3: Implement**

In `matte.py`, add this function above `fg_bbox`:

```python
def _drop_floor_slivers(region: np.ndarray, band: float = 0.15, k_frac: float = 0.012) -> np.ndarray:
    """Open the bottom band of the subject so thin floor slivers fall away, keep the largest part.

    Limited to the bottom band so thin parts higher up (an antenna stem) are not removed.
    """
    ys = np.nonzero(region)[0]
    top, bottom = int(ys.min()), int(ys.max())
    start = int(bottom - band * (bottom - top))
    k = max(3, int(k_frac * max(region.shape)) | 1)
    m = region.astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, kernel)
    m[start:] = opened[start:]
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    if n <= 1:
        raise ValueError("no subject found")
    return labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
```

In `flood_matte`, replace the final line `return np.where(region, 255, 0).astype(np.uint8)` with:

```python
    region = _drop_floor_slivers(region)
    return np.where(region, 255, 0).astype(np.uint8)
```

- [ ] **Step 4: Run the whole pipeline suite**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass (29 tests), `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/matte.py pipeline/tests/test_matte.py
git commit -m "fix(pipeline): matte drops thin floor slivers under the feet"
```

---

### Task 2: Eye marks are painted out completely

`inpaint_marks` masks only pixels darker than luminance 60, dilated 2 px. The white highlight inside each eye and the anti-aliased rim survive, and TripoSG turned them into dents in every spike mesh. Fill each small dark mark's outer contour (which covers the highlight inside it), then dilate in proportion to the subject's width.

**Files:**
- Modify: `pipeline/src/live_mascot_pipeline/eyes.py`
- Test: `pipeline/tests/test_eyes.py`

- [ ] **Step 1: Write the failing test** (append to `pipeline/tests/test_eyes.py`)

```python
import cv2
import numpy as np

from live_mascot_pipeline.eyes import inpaint_marks
from live_mascot_pipeline.matte import flood_matte


def test_inpaint_removes_eye_including_highlight(mascot_rgb):
    img = mascot_rgb.copy()
    eyes = [(102, 115), (153, 115)]  # draw_mascot eye centres at size 256 (int-truncated)
    for ex, ey in eyes:
        cv2.circle(img, (ex - 2, ey - 4), 3, (255, 255, 255), -1)  # white highlight
    alpha = flood_matte(img)
    out = inpaint_marks(img, alpha)
    orange = np.array([255, 148, 102], np.int16)
    for ex, ey in eyes:
        patch = out[ey - 12 : ey + 13, ex - 9 : ex + 10].astype(np.int16)
        assert np.abs(patch - orange).max() < 40
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_eyes.py::test_inpaint_removes_eye_including_highlight -q`
Expected: FAIL (the highlight stays near white, difference > 100).

- [ ] **Step 3: Implement**

In `eyes.py`, replace `inpaint_marks` with:

```python
def _mark_mask(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float) -> np.ndarray:
    """Dark facial marks with their interiors (eye highlights) filled, dilated over the rim."""
    dark = _dark_mask(rgb, alpha, dark_thresh)
    _, _, w, h = fg_bbox(alpha)
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    small = [c for c in contours if cv2.contourArea(c) < 0.05 * w * h]  # never a body outline
    mask = np.zeros_like(dark)
    cv2.drawContours(mask, small, -1, 255, thickness=cv2.FILLED)
    k = max(5, int(0.012 * w) | 1)
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    mask[alpha == 0] = 0
    return mask


def inpaint_marks(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0) -> np.ndarray:
    """Paint over facial marks so the 3D model sees a clean body (no eye dents)."""
    mask = _mark_mask(rgb, alpha, dark_thresh)
    radius = max(5, int(0.012 * fg_bbox(alpha)[2]))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    out = cv2.inpaint(bgr, mask, radius, cv2.INPAINT_TELEA)
    out = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
    out[alpha == 0] = rgb[alpha == 0]
    return out
```

- [ ] **Step 4: Run the whole suite**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass (30 tests).

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/eyes.py pipeline/tests/test_eyes.py
git commit -m "fix(pipeline): paint out eye highlights and rims so meshes have no eye dents"
```

---

### Task 3: Contract v1 in Python

A Pydantic mirror of `packages/live-mascot/src/contract/types.ts`, so the pipeline can't write a block the runtime parser rejects.

**Files:**
- Modify: `pipeline/pyproject.toml` (dependencies)
- Create: `pipeline/src/live_mascot_pipeline/contract.py`
- Test: `pipeline/tests/test_contract.py`

- [ ] **Step 1: Add the new runtime dependencies for this plan**

In `pipeline/pyproject.toml`, set `dependencies` to:
```toml
dependencies = [
  "numpy>=1.26",
  "opencv-python-headless>=4.9",
  "pillow>=10.0",
  "trimesh>=4.4",
  "rtree>=1.2",
  "pydantic>=2.7",
  "scipy>=1.11",
  "fast-simplification>=0.1.7",
]
```
Run: `cd pipeline && uv sync`
Expected: installs pydantic, scipy, fast-simplification.

- [ ] **Step 2: Write the failing test** (`pipeline/tests/test_contract.py`)

```python
import pytest
from pydantic import ValidationError

from live_mascot_pipeline.contract import Anchor, EyeAnchor, MascotMeta, Palette, hex_colour


def _meta(**kw):
    base = dict(
        name="blob",
        palette=Palette(a="#ff9466", b="#ffe6cf"),
        height=1.87,
        eyes=(
            EyeAnchor(pos=(-0.2, 1.3, 0.6), normal=(0, 0, 1), radius=0.1),
            EyeAnchor(pos=(0.2, 1.3, 0.6), normal=(0, 0, 1), radius=0.1),
        ),
        mouth=Anchor(pos=(0, 1.2, 0.62), normal=(0, 0, 1)),
    )
    base.update(kw)
    return MascotMeta(**base)


def test_extras_shape_matches_runtime_contract():
    ex = _meta().extras()
    block = ex["liveMascot"]
    assert block["contract"] == 1
    assert block["pivot"] == [0.0, 0.0, 0.0]
    assert block["eyes"][0]["radius"] == 0.1
    assert block["mouth"]["pos"] == [0.0, 1.2, 0.62]
    assert "cheeks" not in block  # omitted, not null


def test_cheeks_written_when_present():
    c = Anchor(pos=(0.3, 1.2, 0.5), normal=(0.5, 0, 0.8))
    assert len(_meta(cheeks=(c, c)).extras()["liveMascot"]["cheeks"]) == 2


@pytest.mark.parametrize(
    "bad",
    [dict(name="Blob Cat"), dict(height=0), dict(palette={"a": "#FFF", "b": "#ffe6cf"})],
)
def test_invalid_rejected(bad):
    with pytest.raises(ValidationError):
        _meta(**bad)


def test_hex_colour():
    assert hex_colour([255, 148, 102]) == "#ff9466"
```

- [ ] **Step 3: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_contract.py -q`
Expected: FAIL with `ModuleNotFoundError: live_mascot_pipeline.contract`.

- [ ] **Step 4: Implement** (`pipeline/src/live_mascot_pipeline/contract.py`)

```python
"""Contract v1 for the GLB `body` node's extras.liveMascot block.

Mirrors packages/live-mascot/src/contract/types.ts and parse.ts. Anchors are in mesh units,
y up, face toward +z, pivot at the feet centre (ADR 0001 + Revision 2026-12-10).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Vec3 = tuple[float, float, float]
HEX = r"^#[0-9a-f]{6}$"
MAX_GLB_BYTES = 1_000_000


class Anchor(BaseModel):
    pos: Vec3
    normal: Vec3


class EyeAnchor(Anchor):
    radius: float = Field(gt=0)


class Palette(BaseModel):
    a: str = Field(pattern=HEX)
    b: str = Field(pattern=HEX)


class MascotMeta(BaseModel):
    contract: Literal[1] = 1
    name: str = Field(pattern=r"^[a-z0-9-]+$")
    palette: Palette
    height: float = Field(gt=0)
    pivot: Vec3 = (0.0, 0.0, 0.0)
    eyes: tuple[EyeAnchor, EyeAnchor]
    mouth: Anchor
    cheeks: tuple[Anchor, Anchor] | None = None

    def extras(self) -> dict:
        return {"liveMascot": self.model_dump(mode="json", exclude_none=True)}


def hex_colour(rgb) -> str:
    r, g, b = (int(c) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"
```

- [ ] **Step 5: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add pipeline/pyproject.toml pipeline/uv.lock pipeline/src/live_mascot_pipeline/contract.py pipeline/tests/test_contract.py
git commit -m "feat(pipeline): contract v1 model mirroring the runtime parser"
```

---

### Task 4: `Prep2D` stage

One function the batch notebook and `assemble` share. The palette is measured on the **cleaned** image, so painted-out marks don't leave unlabelled holes.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/prep.py`
- Test: `pipeline/tests/test_prep.py`

- [ ] **Step 1: Write the failing test** (`pipeline/tests/test_prep.py`)

```python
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
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_prep.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/prep.py`)

```python
"""Prep2D stage: one reference image -> cutout, clean RGBA, region labels, eyes, bbox."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .eyes import Eye, find_eyes, inpaint_marks
from .matte import fg_bbox, flood_matte, to_rgba
from .palette import two_colour_palette


@dataclass(frozen=True)
class Prep:
    rgba: np.ndarray  # uint8 HxWx4, marks painted out: the ShapeFromImage input
    alpha: np.ndarray  # uint8 HxW, 0 or 255
    labels: np.ndarray  # int8 HxW: 0 = colour a, 1 = colour b, -1 = background
    palette: np.ndarray  # uint8 [2,3], measured (shaded) colours a, b
    eyes: list[Eye]
    bbox: tuple[int, int, int, int]  # x, y, w, h of the subject


def prep2d(rgb: np.ndarray) -> Prep:
    alpha = flood_matte(rgb)
    eyes = find_eyes(rgb, alpha)
    clean = inpaint_marks(rgb, alpha)
    palette, labels = two_colour_palette(clean, alpha)
    return Prep(to_rgba(clean, alpha), alpha, labels, palette, eyes, fg_bbox(alpha))
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 5: Regression check on the spike's 20 real images (not a committed test; the images are gitignored)**

```bash
cd pipeline && uv run python - <<'EOF'
import glob
import numpy as np
from PIL import Image
from live_mascot_pipeline.prep import prep2d
paths = sorted(glob.glob("../spike-out/out/t2i/klein/*.png"))
ok = 0
for p in paths:
    try:
        prep2d(np.asarray(Image.open(p).convert("RGB"))); ok += 1
    except Exception as e:
        print(p, e)
print(f"{ok}/{len(paths)}")
EOF
```
Expected: `20/20`. If `spike-out/` is missing, run `kaggle kernels output kanwarkelide10/live-mascot-spike -p spike-out` first (needs `~/.kaggle/access_token`). Any failure here means Task 1 or 2 regressed the real images: fix before committing.

- [ ] **Step 6: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/prep.py pipeline/tests/test_prep.py
git commit -m "feat(pipeline): Prep2D stage"
```

---

### Task 5: `MeshCleanup` stage

TripoSG gives 1–2 M faces, stray specks and plate fragments, and arbitrary winding. Cleanup keeps the largest component, decimates to ≤ 20,000 faces (≈ 600 KB as GLB, under the 1 MB cap), Taubin-smooths, rotates the front to +z, makes the normals point outward, and moves the feet centre to the origin.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/mesh_cleanup.py`
- Test: `pipeline/tests/test_mesh_cleanup.py`

- [ ] **Step 1: Write the failing tests** (`pipeline/tests/test_mesh_cleanup.py`)

```python
import numpy as np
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


def test_front_axis_rotated_to_plus_z():
    src = trimesh.creation.icosphere(subdivisions=3)
    src.apply_scale((2.0, 1.0, 1.0))  # long along x
    m = clean_mesh(src, front="+x")
    ext = m.extents
    assert ext[2] > 1.8 * ext[0]  # the long axis now runs along z
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd pipeline && uv run pytest tests/test_mesh_cleanup.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/mesh_cleanup.py`)

```python
"""MeshCleanup stage: raw image-to-3D output -> one clean body in contract space.

Contract space: y up, face toward +z, feet centre at the origin (pivot [0,0,0]).
Decimation uses fast-simplification (MIT); TripoSG's own simplify_mesh needs pymeshlab (GPL-3).
"""

from __future__ import annotations

import fast_simplification
import numpy as np
import trimesh

# Rotation about +y that turns the given front axis into +z.
_TO_PLUS_Z = {"+z": 0.0, "-z": np.pi, "+x": -np.pi / 2, "-x": np.pi / 2}


def clean_mesh(
    mesh: trimesh.Trimesh, max_faces: int = 20_000, front: str = "+z", smooth_iters: int = 10
) -> trimesh.Trimesh:
    parts = mesh.split(only_watertight=False)
    m = max(parts, key=lambda p: len(p.faces)) if len(parts) else mesh
    if len(m.faces) > max_faces:
        pts, tris = fast_simplification.simplify(
            np.asarray(m.vertices, np.float32),
            np.asarray(m.faces, np.int32),
            target_count=int(max_faces * 0.98),
        )
        m = trimesh.Trimesh(pts, tris, process=True)
        parts = m.split(only_watertight=False)  # decimation can detach slivers
        m = max(parts, key=lambda p: len(p.faces)) if len(parts) else m
    trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=smooth_iters)
    th = _TO_PLUS_Z[front]
    rot = np.eye(4)
    rot[0, 0], rot[0, 2], rot[2, 0], rot[2, 2] = np.cos(th), np.sin(th), -np.sin(th), np.cos(th)
    m.apply_transform(rot)
    c = m.vertices.mean(axis=0)
    if float(((m.vertices - c) * m.vertex_normals).sum(axis=1).mean()) < 0:
        m.invert()  # TripoSG winding is not guaranteed; the runtime lights outward normals
    lo, hi = m.bounds
    m.apply_translation((-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2))
    return m
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/mesh_cleanup.py pipeline/tests/test_mesh_cleanup.py
git commit -m "feat(pipeline): MeshCleanup stage"
```

---

### Task 6: `RegionAndUV` stage

`_REGION`: each vertex takes the label of the reference pixel it projects onto from the front, using the same bbox mapping as `anchors_from_uv`. Labels are filled outward to the nearest valid pixel (the mesh silhouette is never pixel-exact) and median-smoothed. Back-facing vertices take colour a (ADR 0001).

`TEXCOORD_0`: cylindrical around +y, `u = k·(θ/2π + 0.5)` with θ = 0 at the front, so the seam sits at the back (−z). Faces that straddle the seam get duplicated vertices with `u + k`.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/region_uv.py`
- Test: `pipeline/tests/test_region_uv.py`

- [ ] **Step 1: Write the failing tests** (`pipeline/tests/test_region_uv.py`)

```python
import numpy as np
import trimesh

from live_mascot_pipeline.region_uv import cylindrical_uv, vertex_regions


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
    assert (fu.max(axis=1) - fu.min(axis=1)).max() <= k / 2
    front = np.argmin(np.linalg.norm(m.vertices - np.array([0, 1, 1]), axis=1))
    assert abs(uv[front, 0] - k / 2) < 0.05  # front is mid-texture, seam at the back
    assert uv[:, 1].min() >= 0 and uv[:, 1].max() <= 1.0 + 1e-6
    n = len(m.vertices)
    assert len(src) > n  # seam vertices were duplicated
    assert np.allclose(uv[n:, 0], uv[src[n:], 0] + k)  # each copy sits one wrap further on
    assert np.allclose(uv[n:, 1], uv[src[n:], 1])
    assert faces.shape == m.faces.shape
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd pipeline && uv run pytest tests/test_region_uv.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/region_uv.py`)

```python
"""RegionAndUV stage, on a mesh already in contract space (y up, front +z, feet at y = 0)."""

from __future__ import annotations

import cv2
import numpy as np
import trimesh
from scipy import ndimage


def vertex_regions(
    mesh: trimesh.Trimesh, labels: np.ndarray, bbox: tuple[int, int, int, int]
) -> np.ndarray:
    """Per-vertex _REGION (float32 0/1) projected from the front reference image.

    u = 0 is the subject's left edge as the viewer sees it (-x), v = 0 its top (+y): the same
    mapping as anchors.anchors_from_uv with front "+z".
    """
    idx = ndimage.distance_transform_edt(labels < 0, return_distances=False, return_indices=True)
    filled = labels[idx[0], idx[1]].astype(np.uint8)
    filled = cv2.medianBlur(filled, 7)
    x, y, w, h = bbox
    v = mesh.vertices
    u = (v[:, 0] - v[:, 0].min()) / max(float(np.ptp(v[:, 0])), 1e-9)
    t = (v[:, 1].max() - v[:, 1]) / max(float(np.ptp(v[:, 1])), 1e-9)
    px = np.clip(np.rint(x + u * (w - 1)), 0, filled.shape[1] - 1).astype(np.int64)
    py = np.clip(np.rint(y + t * (h - 1)), 0, filled.shape[0] - 1).astype(np.int64)
    reg = filled[py, px].astype(np.float32)
    reg[mesh.vertex_normals[:, 2] < 0.0] = 0.0  # back faces read as the body colour
    return reg


def cylindrical_uv(
    vertices: np.ndarray, faces: np.ndarray, height: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cylindrical UV around +y, seam at -z. Returns (uv[V',2], faces, src[V']).

    src maps each output vertex to its input vertex; seam vertices appear twice, the copy with
    u + k. k (whole number) wraps the texture so its density around matches its density up.
    """
    theta = np.arctan2(vertices[:, 0], vertices[:, 2])  # 0 at +z, +-pi at -z
    radius = float(np.hypot(vertices[:, 0], vertices[:, 2]).mean())
    k = max(1, int(round(2 * np.pi * radius / height)))
    u = k * (theta / (2 * np.pi) + 0.5)
    v = vertices[:, 1] / height
    n = len(vertices)
    out_faces = np.array(faces, dtype=np.int64, copy=True)
    fu = u[out_faces]
    extra: dict[int, int] = {}
    for fi in np.nonzero(fu.max(axis=1) - fu.min(axis=1) > k / 2)[0]:
        for j in range(3):
            vi = int(out_faces[fi, j])
            if u[vi] < k / 2:
                if vi not in extra:
                    extra[vi] = n + len(extra)
                out_faces[fi, j] = extra[vi]
    dup = np.fromiter(extra.keys(), dtype=np.int64, count=len(extra))
    uv = np.concatenate([np.stack([u, v], 1), np.stack([u[dup] + k, v[dup]], 1)])
    src = np.concatenate([np.arange(n, dtype=np.int64), dup])
    return uv.astype(np.float32), out_faces, src
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/region_uv.py pipeline/tests/test_region_uv.py
git commit -m "feat(pipeline): RegionAndUV stage (front-projected regions, cylindrical UV, seam at -z)"
```

---

### Task 7: `EyeAnchors` stage (eyes, mouth, cheeks)

Eyes come from `anchors_from_uv` (5/5 in the spike). Eye radius in mesh units = normalised radius × mesh width. Mouth and cheeks use the placeholder's proportions: mouth 1.0 eye radius below the eye centres; cheeks 1.4 eye radii outward at mouth height. Cheeks are optional: if either ray misses, both are omitted.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/face.py`
- Test: `pipeline/tests/test_face.py`

- [ ] **Step 1: Write the failing test** (`pipeline/tests/test_face.py`)

```python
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
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_face.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/face.py`)

```python
"""EyeAnchors stage: place the face on a contract-space mesh (front +z).

Mouth and cheeks follow the runtime placeholder's proportions (placeholder.ts, height 2):
mouth 1.0 eye radius below the eye centres, cheeks 1.4 eye radii outward at mouth height.
"""

from __future__ import annotations

import numpy as np
import trimesh

from .anchors import anchors_from_uv
from .contract import Anchor, EyeAnchor
from .eyes import Eye

MOUTH_DROP_R = 1.0
CHEEK_OUT_R = 1.4


def _t(a) -> tuple[float, float, float]:
    return tuple(float(x) for x in a)  # type: ignore[return-value]


def _unit(n) -> tuple[float, float, float]:
    n = np.asarray(n, float)
    return _t(n / max(float(np.linalg.norm(n)), 1e-9))


def face_anchors(
    mesh: trimesh.Trimesh, eyes: list[Eye], bbox: tuple[int, int, int, int]
) -> tuple[list[EyeAnchor], Anchor, list[Anchor] | None]:
    _, _, w, h = bbox
    left, right = sorted(eyes, key=lambda e: e.u)
    width = float(np.ptp(mesh.vertices[:, 0]))
    hits = anchors_from_uv(mesh, [(left.u, left.v), (right.u, right.v)], front="+z")
    eye_anchors = [
        EyeAnchor(pos=_t(p), normal=_unit(n), radius=e.radius * width)
        for (p, n), e in zip(hits, (left, right), strict=True)
    ]
    r_u = (left.radius + right.radius) / 2  # normalised to bbox width
    mouth_v = (left.v + right.v) / 2 + MOUTH_DROP_R * r_u * w / h
    (mp, mn), = anchors_from_uv(mesh, [((left.u + right.u) / 2, mouth_v)], front="+z")
    mouth = Anchor(pos=_t(mp), normal=_unit(mn))
    try:
        ch = anchors_from_uv(
            mesh,
            [(left.u - CHEEK_OUT_R * r_u, mouth_v), (right.u + CHEEK_OUT_R * r_u, mouth_v)],
            front="+z",
        )
        cheeks: list[Anchor] | None = [Anchor(pos=_t(p), normal=_unit(n)) for p, n in ch]
    except ValueError:
        cheeks = None
    return eye_anchors, mouth, cheeks
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/face.py pipeline/tests/test_face.py
git commit -m "feat(pipeline): EyeAnchors stage with mouth and cheeks from eye proportions"
```

---

### Task 8: `ExportGLB` stage

A dependency-free GLB 2.0 writer. trimesh's exporter is not used because the contract needs exact control: one node named `body` carrying the extras, one primitive, the `_REGION` custom attribute, no material.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/glb.py`
- Test: `pipeline/tests/test_glb.py`

- [ ] **Step 1: Write the failing test** (`pipeline/tests/test_glb.py`)

```python
import io
import struct

import numpy as np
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
    data = write_glb(*_tetra(), extras={"liveMascot": {"contract": 1}})
    magic, version, total = struct.unpack_from("<III", data, 0)
    assert (magic, version, total) == (0x46546C67, 2, len(data))
    assert len(data) % 4 == 0
    g = read_glb_json(data)
    assert [n["name"] for n in g["nodes"]] == ["body"]
    assert g["nodes"][0]["extras"] == {"liveMascot": {"contract": 1}}
    prim = g["meshes"][0]["primitives"]
    assert len(prim) == 1 and "material" not in prim[0]
    assert set(prim[0]["attributes"]) == {"POSITION", "NORMAL", "TEXCOORD_0", "_REGION"}
    acc = g["accessors"]
    pos_acc = acc[prim[0]["attributes"]["POSITION"]]
    assert pos_acc["min"] == [-0.6, 0.0, -0.3] and pos_acc["max"] == [0.6, 2.0, 0.6]
    assert acc[prim[0]["attributes"]["_REGION"]]["type"] == "SCALAR"
    assert acc[prim[0]["indices"]]["count"] == 12
    assert "extensionsRequired" not in g


def test_glb_loads_in_trimesh():
    data = write_glb(*_tetra(), extras={"liveMascot": {"contract": 1}})
    m = trimesh.load(io.BytesIO(data), file_type="glb", force="mesh")
    assert len(m.faces) == 4
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_glb.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/glb.py`)

```python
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
    pos = np.ascontiguousarray(positions, np.float32)
    blobs = [
        (pos, "VEC3", _FLOAT, _ARRAY),
        (np.ascontiguousarray(normals, np.float32), "VEC3", _FLOAT, _ARRAY),
        (np.ascontiguousarray(uvs, np.float32), "VEC2", _FLOAT, _ARRAY),
        (np.ascontiguousarray(regions, np.float32).reshape(-1), "SCALAR", _FLOAT, _ARRAY),
        (np.ascontiguousarray(faces, np.uint32).reshape(-1), "SCALAR", _UINT, _ELEMENTS),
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
    js = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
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
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/glb.py pipeline/tests/test_glb.py
git commit -m "feat(pipeline): ExportGLB stage (contract-v1 GLB writer)"
```

---

### Task 9: `assemble` + `assemble` CLI

Composes the CPU stages: `clean_mesh → vertex_regions → cylindrical_uv → face_anchors → write_glb`. Input: the `Prep` of the reference image that was fed to TripoSG, and the raw mesh.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/assemble.py`
- Modify: `pipeline/src/live_mascot_pipeline/cli.py`
- Test: `pipeline/tests/test_assemble.py`

- [ ] **Step 1: Write the failing tests** (`pipeline/tests/test_assemble.py`)

```python
import json

import numpy as np
import trimesh
from PIL import Image

from live_mascot_pipeline.assemble import assemble
from live_mascot_pipeline.cli import main
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.glb import read_glb_json
from live_mascot_pipeline.prep import prep2d


def _raw_mesh() -> trimesh.Trimesh:
    return trimesh.creation.icosphere(subdivisions=5, radius=1.0)  # 20480 faces, centred


def test_assemble_writes_a_contract_glb(grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), _raw_mesh(), name="blob",
                   palette=Palette(a="#ff9466", b="#ffe6cf"))
    g = read_glb_json(out.glb)
    block = g["nodes"][0]["extras"]["liveMascot"]
    assert block["name"] == "blob" and block["palette"] == {"a": "#ff9466", "b": "#ffe6cf"}
    assert abs(block["height"] - 2.0) < 0.05
    assert block["pivot"] == [0.0, 0.0, 0.0]
    assert all(e["pos"][2] > 0.5 for e in block["eyes"])
    assert 0.02 < out.report["region_b_share"] < 0.5  # the belly, front only
    assert out.report["faces"] <= 20_000
    assert len(out.glb) < 1_000_000


def test_measured_palette_used_when_none_given(grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), _raw_mesh(), name="blob")
    pal = out.meta.palette
    assert pal.a.startswith("#") and pal.a != pal.b


def test_cli_assemble(tmp_path, grey_mascot_rgb):
    img, mesh, glb = tmp_path / "ref.png", tmp_path / "raw.glb", tmp_path / "out.glb"
    Image.fromarray(grey_mascot_rgb).save(img)
    _raw_mesh().export(mesh)
    rc = main(["assemble", str(img), str(mesh), "--name", "blob", "--palette", "#ff9466",
               "#ffe6cf", "--out", str(glb)])
    assert rc == 0
    assert read_glb_json(glb.read_bytes())["nodes"][0]["name"] == "body"
    assert json.loads((tmp_path / "out.json").read_text())["faces"] <= 20_000
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd pipeline && uv run pytest tests/test_assemble.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/assemble.py`)

```python
"""Compose the CPU stages: Prep2D output + raw mesh -> contract-v1 GLB bytes."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

from .contract import MascotMeta, Palette, hex_colour
from .face import face_anchors
from .glb import write_glb
from .mesh_cleanup import clean_mesh
from .prep import Prep
from .region_uv import cylindrical_uv, vertex_regions


@dataclass(frozen=True)
class Assembled:
    glb: bytes
    meta: MascotMeta
    report: dict


def assemble(
    prep: Prep,
    raw_mesh: trimesh.Trimesh,
    name: str,
    palette: Palette | None = None,
    max_faces: int = 20_000,
    front: str = "+z",
) -> Assembled:
    mesh = clean_mesh(raw_mesh, max_faces=max_faces, front=front)
    regions = vertex_regions(mesh, prep.labels, prep.bbox)
    height = float(mesh.bounds[1, 1] - mesh.bounds[0, 1])
    uv, faces, src = cylindrical_uv(mesh.vertices, mesh.faces, height)
    eyes, mouth, cheeks = face_anchors(mesh, prep.eyes, prep.bbox)
    meta = MascotMeta(
        name=name,
        palette=palette
        or Palette(a=hex_colour(prep.palette[0]), b=hex_colour(prep.palette[1])),
        height=height,
        eyes=(eyes[0], eyes[1]),
        mouth=mouth,
        cheeks=(cheeks[0], cheeks[1]) if cheeks else None,
    )
    glb = write_glb(
        mesh.vertices[src], mesh.vertex_normals[src], uv, regions[src], faces, meta.extras()
    )
    report = {
        "name": name,
        "faces": int(len(faces)),
        "vertices": int(len(src)),
        "bytes": len(glb),
        "height": round(height, 4),
        "region_b_share": round(float(np.mean(regions)), 4),
        "cheeks": cheeks is not None,
    }
    return Assembled(glb, meta, report)
```

- [ ] **Step 4: Add the CLI command**

In `cli.py`, add the imports:
```python
import numpy as np  # already imported
from PIL import Image

from .assemble import assemble
from .contract import Palette
from .prep import prep2d
```
Add this function below `_anchor_check`:
```python
def _assemble(args: argparse.Namespace) -> int:
    rgb = np.asarray(Image.open(args.image).convert("RGB"))
    raw = trimesh.load(args.mesh, force="mesh")
    palette = Palette(a=args.palette[0], b=args.palette[1]) if args.palette else None
    out = assemble(prep2d(rgb), raw, name=args.name, palette=palette, front=args.front)
    dest = Path(args.out)
    dest.write_bytes(out.glb)
    dest.with_suffix(".json").write_text(json.dumps(out.report, indent=2), encoding="utf-8")
    print(json.dumps(out.report))
    return 0
```
In `main`, before `args = p.parse_args(argv)`, register it:
```python
    s = sub.add_parser("assemble", help="reference image + raw mesh -> contract GLB")
    s.add_argument("image", help="the reference PNG that was fed to image-to-3D")
    s.add_argument("mesh", help="raw mesh from image-to-3D")
    s.add_argument("--name", required=True)
    s.add_argument("--palette", nargs=2, metavar=("A", "B"), help="#rrggbb #rrggbb")
    s.add_argument("--front", choices=sorted(AXES), default="+z")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=_assemble)
```

- [ ] **Step 5: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 6: Run on a real spike output (not committed)**

```bash
cd pipeline
uv run live-mascot-pipeline assemble ../spike-out2/out/t2i/klein/0_1.png ../spike-out2/out/mesh/klein/0.glb --name blob --palette "#ff9466" "#ffe6cf" --out ../spike-out2/blob.glb
```
Expected: a JSON report with `faces ≤ 20000`, `bytes < 1000000`, `region_b_share` between 0.05 and 0.4 (the cream belly). If `spike-out2/` is missing, download it: `kaggle kernels output kanwarkelide10/live-mascot-spike -p spike-out2` (version 2 outputs; the raw mesh there is already 20k faces).

- [ ] **Step 7: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/assemble.py pipeline/src/live_mascot_pipeline/cli.py pipeline/tests/test_assemble.py
git commit -m "feat(pipeline): assemble CPU stages into a contract GLB, with CLI"
```

---

### Task 10: `finalize`: optimize, then the canonical validator

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/finalize.py`
- Test: `pipeline/tests/test_finalize.py`

- [ ] **Step 1: Write the failing tests** (`pipeline/tests/test_finalize.py`)

```python
import shutil

import pytest
import trimesh

from live_mascot_pipeline.assemble import assemble
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.finalize import REPO, FinalizeError, finalize
from live_mascot_pipeline.glb import read_glb_json
from live_mascot_pipeline.prep import prep2d

needs_node = pytest.mark.skipif(
    shutil.which("node") is None
    or shutil.which("npx") is None
    or not (REPO / "packages/live-mascot/dist").is_dir(),
    reason="needs node, npx and a built live-mascot package (pnpm --filter live-mascot build)",
)


@needs_node
def test_finalize_keeps_contract_and_validates(tmp_path, grey_mascot_rgb):
    raw = trimesh.creation.icosphere(subdivisions=5)
    out = assemble(prep2d(grey_mascot_rgb), raw, name="blob",
                   palette=Palette(a="#ff9466", b="#ffe6cf"))
    src, dest = tmp_path / "in.glb", tmp_path / "out.glb"
    src.write_bytes(out.glb)
    finalize(src, dest)
    g = read_glb_json(dest.read_bytes())
    body = [n for n in g["nodes"] if n.get("name") == "body"]
    assert len(body) == 1 and body[0]["extras"]["liveMascot"]["name"] == "blob"


@needs_node
def test_finalize_rejects_a_broken_glb(tmp_path):
    src = tmp_path / "in.glb"
    trimesh.creation.box().export(src)  # no body node, no contract
    with pytest.raises(FinalizeError, match="FAIL"):
        finalize(src, tmp_path / "out.glb")
```

- [ ] **Step 2: Run them to see them fail**

Run: `pnpm --filter live-mascot build && cd pipeline && uv run pytest tests/test_finalize.py -q`
Expected: FAIL with `ModuleNotFoundError` (not skipped: node is installed on the laptop).

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/finalize.py`)

```python
"""Last pipeline stages: gltf-transform optimize (no compression), then the canonical validator.

Compression is not part of contract v1 (ADR 0001 Revision): --compress false. The pipeline
already decimated, so --simplify false. The validator is the TypeScript one in
packages/live-mascot, so the package must be built (pnpm --filter live-mascot build).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"
VALIDATOR = REPO / "packages" / "live-mascot" / "bin" / "live-mascot.mjs"


class FinalizeError(RuntimeError):
    pass


def _tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise FinalizeError(f"{name} not found on PATH")
    return path


def finalize(src: Path, dest: Path) -> str:
    """Optimise src into dest and validate dest. Returns the validator's output."""
    if not (REPO / "packages" / "live-mascot" / "dist").is_dir():
        raise FinalizeError("build the runtime first: pnpm --filter live-mascot build")
    dest.parent.mkdir(parents=True, exist_ok=True)
    opt = subprocess.run(
        [_tool("npx"), "--yes", GLTF_TRANSFORM, "optimize", str(src), str(dest),
         "--compress", "false", "--texture-compress", "false", "--simplify", "false"],
        capture_output=True, text=True,
    )
    if opt.returncode != 0:
        raise FinalizeError(f"gltf-transform failed:\n{opt.stdout}\n{opt.stderr}")
    val = subprocess.run([_tool("node"), str(VALIDATOR), "validate", str(dest)],
                         capture_output=True, text=True)
    if val.returncode != 0:
        raise FinalizeError(f"{val.stdout}{val.stderr}")
    return val.stdout
```

- [ ] **Step 4: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass, including both finalize tests (not skipped).

- [ ] **Step 5: Finalize the real asset from Task 9 Step 6 (not committed)**

```bash
cd pipeline && uv run python -c "from pathlib import Path; from live_mascot_pipeline.finalize import finalize; print(finalize(Path('../spike-out2/blob.glb'), Path('../spike-out2/blob.final.glb')))"
```
Expected: `ok   ../spike-out2/blob.final.glb`.

- [ ] **Step 6: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/finalize.py pipeline/tests/test_finalize.py
git commit -m "feat(pipeline): finalize with gltf-transform optimize and the canonical validator"
```

---

### Task 11: Stage interfaces + GPU wrappers

`TextToImage` and `ShapeFromImage` are the interfaces named in `CODEBASE-ARCHITECTURE.md`. The klein and TripoSG wrappers move the spike's proven code into the package, so the batch notebook (and the Space in Plan 5) import one implementation. All heavy imports happen inside methods, so the module imports on the laptop without torch.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/stages.py`
- Create: `pipeline/src/live_mascot_pipeline/gpu.py`
- Test: `pipeline/tests/test_stages.py`

- [ ] **Step 1: Write the failing test** (`pipeline/tests/test_stages.py`)

```python
import importlib
import sys


def test_gpu_module_imports_without_torch():
    sys.modules.pop("torch", None)
    gpu = importlib.import_module("live_mascot_pipeline.gpu")
    assert "torch" not in sys.modules
    assert gpu.KLEIN_REPO == "black-forest-labs/FLUX.2-klein-4B"
    assert gpu.TRIPOSG_COMMIT == "fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c"


def test_wrappers_match_stage_protocols():
    from live_mascot_pipeline.gpu import KleinTextToImage, TripoSGShape
    from live_mascot_pipeline.stages import ShapeFromImage, TextToImage

    assert callable(KleinTextToImage.__call__) and callable(TripoSGShape.__call__)
    assert {"__call__"} <= set(dir(TextToImage)) and {"__call__"} <= set(dir(ShapeFromImage))
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_stages.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the protocols** (`pipeline/src/live_mascot_pipeline/stages.py`)

```python
"""GPU stage interfaces. A better model slots in behind one without touching the contract."""

from __future__ import annotations

from typing import Protocol

import numpy as np
import trimesh


class TextToImage(Protocol):
    def __call__(self, prompt: str, seed: int) -> np.ndarray | None:
        """RGB uint8 HxWx3, or None when the model produced a black or NaN image."""


class ShapeFromImage(Protocol):
    def __call__(self, rgba_path: str, seed: int) -> trimesh.Trimesh:
        """Raw mesh from an RGBA cutout (alpha = subject). Front +z, y up for TripoSG."""
```

- [ ] **Step 4: Implement the wrappers** (`pipeline/src/live_mascot_pipeline/gpu.py`)

```python
"""klein + TripoSG behind the stage interfaces. Kaggle/ZeroGPU only: needs CUDA, torch,
diffusers 0.42.1 and a TripoSG checkout. Settings are the ones the spike passed with
(docs/spikes/2026-12-spike-results.json).
"""

from __future__ import annotations

import os
import sys

import numpy as np
import trimesh

KLEIN_REPO = "black-forest-labs/FLUX.2-klein-4B"
TRIPOSG_REPO = "https://github.com/VAST-AI-Research/TripoSG.git"
TRIPOSG_COMMIT = "fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c"
TRIPOSG_WEIGHTS = "VAST-AI/TripoSG"


class KleinTextToImage:
    """FLUX.2 klein 4B, fp16, CPU offload, 4 steps, guidance 1.0 (~25 s per 1024² on a T4)."""

    def __init__(self) -> None:
        import torch
        from diffusers import Flux2KleinPipeline

        self._torch = torch
        self.pipe = Flux2KleinPipeline.from_pretrained(KLEIN_REPO, torch_dtype=torch.float16)
        self.pipe.enable_model_cpu_offload()

    def __call__(self, prompt: str, seed: int) -> np.ndarray | None:
        torch = self._torch
        f = self.pipe(prompt=prompt, height=1024, width=1024, output_type="np",
                      num_inference_steps=4, guidance_scale=1.0,
                      generator=torch.Generator("cuda").manual_seed(seed)).images[0]
        if np.isnan(f).any():
            return None
        arr = (f.clip(0, 1) * 255).round().astype(np.uint8)
        return None if arr.max() < 8 else arr


class TripoSGShape:
    """TripoSG (MIT), fp16. RMBG-1.4 (non-commercial) is never loaded: rmbg_net stays None,
    so the input must carry its own alpha (the Prep2D cutout)."""

    def __init__(self, repo_dir: str, weights_dir: str = "/tmp/weights/TripoSG") -> None:
        import torch

        sys.path[:0] = [repo_dir, os.path.join(repo_dir, "scripts")]
        import diffusers.models.normalization as dn

        if not hasattr(dn, "LayerNorm"):  # removed in newer diffusers; TripoSG imports it
            dn.LayerNorm = torch.nn.LayerNorm
        # diffusers >= 0.42 loads custom component classes only if they are already imported.
        import triposg.models.autoencoders.autoencoder_kl_triposg  # noqa: F401
        import triposg.models.transformers.triposg_transformer  # noqa: F401
        import triposg.schedulers.scheduling_rectified_flow  # noqa: F401
        from huggingface_hub import snapshot_download
        from triposg.pipelines.pipeline_triposg import TripoSGPipeline

        self._torch = torch
        snapshot_download(repo_id=TRIPOSG_WEIGHTS, local_dir=weights_dir)
        self.pipe = TripoSGPipeline.from_pretrained(weights_dir).to("cuda", torch.float16)

    def __call__(self, rgba_path: str, seed: int = 42) -> trimesh.Trimesh:
        from image_process import prepare_image

        torch = self._torch
        img = prepare_image(rgba_path, bg_color=np.array([1.0, 1.0, 1.0]), rmbg_net=None)
        out = self.pipe(image=img, generator=torch.Generator("cuda").manual_seed(seed),
                        num_inference_steps=50, guidance_scale=7.0).samples[0]
        return trimesh.Trimesh(out[0].astype(np.float32), np.ascontiguousarray(out[1]),
                               process=False)
```

- [ ] **Step 5: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/stages.py pipeline/src/live_mascot_pipeline/gpu.py pipeline/tests/test_stages.py
git commit -m "feat(pipeline): TextToImage/ShapeFromImage interfaces with klein and TripoSG wrappers"
```

---

### Task 12: Preview renders for picking

A CPU render of a contract GLB: front, side and back, faces painted in the GLB's palette by `_REGION`, eyes as dark discs at the anchors, mouth as a small dot. Close enough to the runtime to judge a template: shape, region placement, face placement, eye dents, plates under the feet.

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/preview.py`
- Modify: `pipeline/src/live_mascot_pipeline/cli.py`
- Test: `pipeline/tests/test_preview.py`

- [ ] **Step 1: Write the failing test** (`pipeline/tests/test_preview.py`)

```python
import numpy as np
import trimesh

from live_mascot_pipeline.assemble import assemble
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.preview import contact_sheet, render_views
from live_mascot_pipeline.prep import prep2d


def test_render_views_paints_palette_and_eyes(grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), trimesh.creation.icosphere(subdivisions=4),
                   name="blob", palette=Palette(a="#ff9466", b="#ffe6cf"))
    img = np.asarray(render_views(out.glb, size=160))
    assert img.shape == (160, 480, 3)
    front = img[:, :160].reshape(-1, 3).astype(int)
    near_a = np.abs(front - [255, 148, 102]).max(axis=1) < 90
    dark = front.max(axis=1) < 50
    assert near_a.sum() > 500  # body in colour a (shaded)
    assert dark.sum() > 10  # eyes drawn


def test_contact_sheet_labels_rows(tmp_path, grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), trimesh.creation.icosphere(subdivisions=3),
                   name="blob")
    p = tmp_path / "blob_1.glb"
    p.write_bytes(out.glb)
    sheet = contact_sheet([p], size=120)
    assert sheet.size == (360 + 160, 120)
```

- [ ] **Step 2: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_preview.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** (`pipeline/src/live_mascot_pipeline/preview.py`)

```python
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
    return body["extras"]["liveMascot"], attrs, acc(prim["indices"]).reshape(-1, 3)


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
            ctr = (int((p[0] - centre[0]) * scale + size / 2), int(size / 2 - (p[1] - centre[1]) * scale))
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
```

- [ ] **Step 4: Add the CLI command**

In `cli.py`, add `from .preview import contact_sheet` and:
```python
def _preview(args: argparse.Namespace) -> int:
    paths = sorted(Path(args.dir).glob("*.glb"))
    if not paths:
        print(f"no .glb files in {args.dir}", file=sys.stderr)
        return 1
    contact_sheet(paths, size=args.size).save(args.out)
    print(f"wrote {args.out} ({len(paths)} mascots)")
    return 0
```
Register in `main`:
```python
    v = sub.add_parser("preview", help="contact sheet of every GLB in a folder")
    v.add_argument("dir")
    v.add_argument("--out", required=True)
    v.add_argument("--size", type=int, default=200)
    v.set_defaults(fn=_preview)
```

- [ ] **Step 5: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 6: Look at the real asset (not committed)**

```bash
cd pipeline && mkdir -p ../spike-out2/assembled && cp ../spike-out2/blob.glb ../spike-out2/assembled/ && uv run live-mascot-pipeline preview ../spike-out2/assembled --out ../spike-out2/assembled.png
```
Open `spike-out2/assembled.png` with the Read tool. Expected: an orange body with a cream belly on the front only, two dark eyes on the face, a mouth just below, a plain orange back. Record anything off in the task report.

- [ ] **Step 7: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/preview.py pipeline/src/live_mascot_pipeline/cli.py pipeline/tests/test_preview.py
git commit -m "feat(pipeline): preview contact sheet for picking templates"
```

---

### Task 13: Catalogue, template index, `pick`, `check-templates`

`templates/catalogue.json` is the input spec for the batch. `templates/index.json` is the output that Plan 4's skill reads. `pick` finalises one chosen seed into `templates/<name>.glb` and writes its index entry. `check-templates` is the CI gate.

**Files:**
- Create: `templates/catalogue.json`
- Create: `pipeline/src/live_mascot_pipeline/templates.py`
- Modify: `pipeline/src/live_mascot_pipeline/cli.py`
- Test: `pipeline/tests/test_templates.py`

- [ ] **Step 1: Write the catalogue** (`templates/catalogue.json`)

Prompt colours are words for the image model. `palette` is the clean colour pair that ships (Decision 2). `a` is the larger body colour, matching Prep2D's rule that colour a is the larger cluster.

```json
{
  "version": 1,
  "seeds": [1, 2, 3],
  "templates": [
    {"name": "blob", "subject": "round blob creature", "prompt_colours": ["soft orange", "cream white"], "palette": {"a": "#ff9466", "b": "#ffe6cf"}, "tags": ["blob", "simple", "friendly", "orange", "default"], "description": "A round, friendly blob with a cream belly. The most neutral pick: works for any app."},
    {"name": "ghost", "subject": "little ghost", "prompt_colours": ["soft lavender", "white"], "palette": {"a": "#b9a7f2", "b": "#f6f3ff"}, "tags": ["ghost", "spooky", "cute", "purple", "night"], "description": "A soft lavender ghost. Good for empty states, dark modes and playful 404 pages."},
    {"name": "cat", "subject": "chibi cat with round ears", "prompt_colours": ["ginger orange", "cream white"], "palette": {"a": "#f4a259", "b": "#fff1dc"}, "tags": ["cat", "animal", "pet", "orange", "cozy"], "description": "A ginger chibi cat with a cream face. Pets, social and cozy consumer apps."},
    {"name": "bear", "subject": "chibi bear with round ears", "prompt_colours": ["honey brown", "beige"], "palette": {"a": "#c8875a", "b": "#f3dcc0"}, "tags": ["bear", "animal", "warm", "brown", "finance"], "description": "A honey-brown bear with a beige muzzle. Warm and trustworthy: finance, health, kids."},
    {"name": "bunny", "subject": "bunny with two rounded ears", "prompt_colours": ["soft pink", "white"], "palette": {"a": "#f7b2c4", "b": "#fff5f7"}, "tags": ["bunny", "rabbit", "animal", "pink", "soft"], "description": "A pink bunny with tall rounded ears. Gentle onboarding, wellness and journaling apps."},
    {"name": "penguin", "subject": "chubby penguin", "prompt_colours": ["navy blue", "white"], "palette": {"a": "#3d4f7d", "b": "#f4f6fb"}, "tags": ["penguin", "bird", "cold", "blue", "dark"], "description": "A chubby navy penguin with a white face and belly. Winter, cold-storage and calm apps."},
    {"name": "otter", "subject": "baby otter", "prompt_colours": ["warm brown", "cream"], "palette": {"a": "#a8714f", "b": "#f2dcc2"}, "tags": ["otter", "animal", "water", "brown", "playful"], "description": "A baby otter with a cream face. Playful: chat, messaging and community apps."},
    {"name": "robot", "subject": "small round robot with a rounded antenna ball", "prompt_colours": ["teal", "light grey"], "palette": {"a": "#4fb3a9", "b": "#e7eef0"}, "tags": ["robot", "tech", "ai", "assistant", "teal"], "description": "A round teal robot with an antenna ball. AI assistants, dev tools and automation."},
    {"name": "cloud", "subject": "smiling cloud creature", "prompt_colours": ["sky blue", "white"], "palette": {"a": "#8ec5ff", "b": "#f7fbff"}, "tags": ["cloud", "weather", "sky", "blue", "sync"], "description": "A puffy sky-blue cloud. Storage, sync, weather and anything that uploads."},
    {"name": "frog", "subject": "little frog", "prompt_colours": ["leaf green", "pale yellow"], "palette": {"a": "#7ccf6b", "b": "#f4f7c9"}, "tags": ["frog", "animal", "green", "nature", "fun"], "description": "A little green frog with a pale belly. Habits, games, nature and growth apps."},
    {"name": "chick", "subject": "round baby chick", "prompt_colours": ["sunny yellow", "soft orange"], "palette": {"a": "#ffd23f", "b": "#ff9f45"}, "tags": ["chick", "bird", "yellow", "new", "beginner"], "description": "A sunny yellow chick with orange beak and feet. Beginners, learning and first-run screens."},
    {"name": "dino", "subject": "chubby baby dinosaur with rounded spikes", "prompt_colours": ["mint green", "cream"], "palette": {"a": "#7fd8b3", "b": "#fff4d6"}, "tags": ["dino", "dinosaur", "green", "kids", "playful"], "description": "A chubby mint baby dinosaur. Kids, games and offline or error screens."}
  ]
}
```

- [ ] **Step 2: Write the failing tests** (`pipeline/tests/test_templates.py`)

```python
import json
from pathlib import Path

import pytest

from live_mascot_pipeline import templates as T

REPO = Path(__file__).resolve().parents[2]


def test_shipped_catalogue_is_valid():
    cat = T.load_catalogue(REPO / "templates" / "catalogue.json")
    assert len(cat.templates) == 12
    assert len({t.name for t in cat.templates}) == 12


def test_pick_finalises_and_writes_index(tmp_path, monkeypatch):
    run = tmp_path / "run" / "glb"
    run.mkdir(parents=True)
    (run / "blob_2.glb").write_bytes(b"glTF-placeholder")
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "catalogue.json").write_text((REPO / "templates" / "catalogue.json").read_text())

    def fake_finalize(src: Path, dest: Path) -> str:
        dest.write_bytes(src.read_bytes())
        return "ok"

    monkeypatch.setattr(T, "finalize", fake_finalize)
    T.pick(run, "blob", 2, tdir)
    assert (tdir / "blob.glb").read_bytes() == b"glTF-placeholder"
    idx = json.loads((tdir / "index.json").read_text())
    entry = idx["templates"][0]
    assert entry["name"] == "blob" and entry["file"] == "blob.glb"
    assert entry["palette"] == {"a": "#ff9466", "b": "#ffe6cf"}
    assert entry["bytes"] == len(b"glTF-placeholder")
    assert entry["source"] == {"seed": 2}


def test_pick_unknown_name_fails(tmp_path):
    with pytest.raises(KeyError):
        T.pick(tmp_path, "unicorn", 1, REPO / "templates")


def test_check_templates_finds_mismatches(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps({"version": 1, "templates": [
        {"name": "blob", "file": "blob.glb", "description": "d", "tags": ["t"],
         "palette": {"a": "#ff9466", "b": "#ffe6cf"}, "bytes": 4, "source": {"seed": 1}}]}))
    (tmp_path / "blob.glb").write_bytes(b"1234")
    (tmp_path / "extra.glb").write_bytes(b"1234")
    errors = T.check_templates(tmp_path, minimum=2)
    assert any("extra.glb" in e for e in errors)
    assert any("at least 2" in e for e in errors)
```

- [ ] **Step 3: Run them to see them fail**

Run: `cd pipeline && uv run pytest tests/test_templates.py -q`
Expected: FAIL with `ImportError`.

- [ ] **Step 4: Implement** (`pipeline/src/live_mascot_pipeline/templates.py`)

```python
"""Template catalogue (batch input), index.json (shipped output), pick and the CI check."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from .contract import MAX_GLB_BYTES, Palette
from .finalize import finalize

NAME = r"^[a-z0-9-]+$"


class CatalogueEntry(BaseModel):
    name: str = Field(pattern=NAME)
    subject: str
    prompt_colours: tuple[str, str]
    palette: Palette
    tags: list[str] = Field(min_length=1)
    description: str


class Catalogue(BaseModel):
    version: int = 1
    seeds: list[int] = Field(min_length=1)
    templates: list[CatalogueEntry]


class IndexEntry(BaseModel):
    name: str = Field(pattern=NAME)
    file: str
    description: str
    tags: list[str] = Field(min_length=1)
    palette: Palette
    bytes: int = Field(gt=0, le=MAX_GLB_BYTES)
    source: dict


class TemplateIndex(BaseModel):
    version: int = 1
    templates: list[IndexEntry] = []


def load_catalogue(path: Path) -> Catalogue:
    return Catalogue.model_validate_json(path.read_text(encoding="utf-8"))


def _load_index(path: Path) -> TemplateIndex:
    if not path.exists():
        return TemplateIndex()
    return TemplateIndex.model_validate_json(path.read_text(encoding="utf-8"))


def pick(glb_dir: Path, name: str, seed: int, templates_dir: Path) -> Path:
    """Finalise glb_dir/<name>_<seed>.glb into templates_dir/<name>.glb and index it."""
    cat = {t.name: t for t in load_catalogue(templates_dir / "catalogue.json").templates}
    entry = cat[name]  # KeyError for a name not in the catalogue
    dest = templates_dir / f"{name}.glb"
    finalize(glb_dir / f"{name}_{seed}.glb", dest)
    index = _load_index(templates_dir / "index.json")
    others = [t for t in index.templates if t.name != name]
    others.append(IndexEntry(
        name=name, file=dest.name, description=entry.description, tags=entry.tags,
        palette=entry.palette, bytes=dest.stat().st_size, source={"seed": seed},
    ))
    index.templates = sorted(others, key=lambda t: t.name)
    (templates_dir / "index.json").write_text(index.model_dump_json(indent=2) + "\n",
                                              encoding="utf-8")
    return dest


def check_templates(templates_dir: Path, minimum: int = 12) -> list[str]:
    errors: list[str] = []
    try:
        index = _load_index(templates_dir / "index.json")
    except ValueError as e:
        return [f"index.json invalid: {e}"]
    listed = {t.file for t in index.templates}
    on_disk = {p.name for p in templates_dir.glob("*.glb")}
    for f in sorted(on_disk - listed):
        errors.append(f"{f} is not listed in index.json")
    for f in sorted(listed - on_disk):
        errors.append(f"index.json lists {f}, which does not exist")
    for t in index.templates:
        p = templates_dir / t.file
        if t.file != f"{t.name}.glb":
            errors.append(f"{t.name}: file must be {t.name}.glb")
        if p.exists() and p.stat().st_size != t.bytes:
            errors.append(f"{t.file}: index says {t.bytes} bytes, file has {p.stat().st_size}")
    if len(index.templates) < minimum:
        errors.append(f"need at least {minimum} templates, found {len(index.templates)}")
    return errors
```

- [ ] **Step 5: Add the CLI commands**

In `cli.py`, add `from . import templates as tpl` and:
```python
def _pick(args: argparse.Namespace) -> int:
    dest = tpl.pick(Path(args.glb_dir), args.name, args.seed, Path(args.templates))
    print(f"picked {args.name} seed {args.seed} -> {dest}")
    return 0


def _check_templates(args: argparse.Namespace) -> int:
    errors = tpl.check_templates(Path(args.templates), minimum=args.minimum)
    for e in errors:
        print(f"FAIL {e}", file=sys.stderr)
    if not errors:
        print("templates ok")
    return 1 if errors else 0
```
Register in `main`:
```python
    k = sub.add_parser("pick", help="finalise one seed into templates/ and index it")
    k.add_argument("glb_dir")
    k.add_argument("name")
    k.add_argument("seed", type=int)
    k.add_argument("--templates", default="templates")
    k.set_defaults(fn=_pick)
    c = sub.add_parser("check-templates", help="index.json and files agree (CI gate)")
    c.add_argument("templates", nargs="?", default="templates")
    c.add_argument("--minimum", type=int, default=12)
    c.set_defaults(fn=_check_templates)
```

- [ ] **Step 6: Run the tests**

Run: `cd pipeline && uv run pytest -q && uv run ruff check .`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add templates/catalogue.json pipeline/src/live_mascot_pipeline/templates.py pipeline/src/live_mascot_pipeline/cli.py pipeline/tests/test_templates.py
git commit -m "feat(templates): catalogue, index model, pick and check-templates"
```

---

### Task 14: Kaggle batch notebook

Generates every catalogue entry × seed (12 × 3 = 36) through klein → Prep2D → TripoSG → assemble.

Expected GPU time from the spike timings, not yet measured for this run:
- klein: ~2.3 min load + 36 × 25 s ≈ 17 min;
- TripoSG: ~4 min weights + 36 × ~95 s ≈ 61 min;
- total ≈ 1.4 h of the weekly quota.

**Files:**
- Create: `notebooks/kaggle/batch/batch.py`
- Modify: `scripts/kaggle_prepare.py`

- [ ] **Step 1: Make `kaggle_prepare.py` handle both kernels and bundle the catalogue**

Replace the `main()` function in `scripts/kaggle_prepare.py` with:

```python
def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", choices=["spike", "batch"], default="spike")
    kernel_name = ap.parse_args().kernel
    user = kaggle_username()
    ds = ROOT / "dist" / "kaggle-pipeline"
    if ds.exists():
        shutil.rmtree(ds)
    shutil.copytree(ROOT / "pipeline" / "src", ds / "src",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "templates" / "catalogue.json", ds / "catalogue.json")
    (ds / "dataset-metadata.json").write_text(json.dumps({
        "title": "live-mascot-pipeline",
        "id": f"{user}/live-mascot-pipeline",
        "licenses": [{"name": "other"}],
    }, indent=2))
    kernel = ROOT / "notebooks" / "kaggle" / kernel_name
    (kernel / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/live-mascot-{kernel_name}",
        "title": f"live-mascot-{kernel_name}",
        "code_file": f"{kernel_name}.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [f"{user}/live-mascot-pipeline"],
        "competition_sources": [],
        "kernel_sources": [],
    }, indent=2))
    print(f"dataset at {ds}\nkernel metadata for {user}/live-mascot-{kernel_name}")
```
Add `notebooks/kaggle/batch/kernel-metadata.json` to `.gitignore`, next to the spike's line (check the existing ignore with `git check-ignore -v notebooks/kaggle/spike/kernel-metadata.json` and mirror it).

Run: `uv run --project pipeline python scripts/kaggle_prepare.py --kernel batch`
Expected: `kernel metadata for kanwarkelide10/live-mascot-batch`; `dist/kaggle-pipeline/catalogue.json` exists.

- [ ] **Step 2: Write the notebook** (`notebooks/kaggle/batch/batch.py`)

```python
"""live-mascot template batch (Kaggle T4): catalogue x seeds -> contract GLBs (pre-finalize).

Outputs in /kaggle/working/out (finalize + pick run on the laptop, see Plan 3 Task 16):
  t2i/<name>_<seed>.png     klein reference
  prep/<name>_<seed>.png    clean RGBA cutout (TripoSG input)
  raw/<name>_<seed>.glb     TripoSG mesh decimated to 100k faces (re-assemble without a GPU)
  glb/<name>_<seed>.glb     assembled contract GLB
  results.json              timings, failures, assemble reports
"""

import gc
import glob
import json
import os
import subprocess
import sys
import time
import traceback

OUT = "/kaggle/working/out"
TRIPOSG = "/kaggle/working/TripoSG"


def sh(cmd: str) -> None:
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


sh("pip install -q -U diffusers==0.42.1 transformers accelerate trimesh rtree "
   "opencv-python-headless scikit-image sentencepiece pydantic scipy fast-simplification")

pkg = glob.glob("/kaggle/input/**/live_mascot_pipeline/__init__.py", recursive=True)
assert pkg, "pipeline dataset not mounted"
sys.path.insert(0, os.path.dirname(os.path.dirname(pkg[0])))
CATALOGUE = glob.glob("/kaggle/input/**/catalogue.json", recursive=True)[0]

import fast_simplification  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import trimesh  # noqa: E402
from PIL import Image  # noqa: E402

from live_mascot_pipeline.assemble import assemble  # noqa: E402
from live_mascot_pipeline.gpu import TRIPOSG_COMMIT, TRIPOSG_REPO  # noqa: E402
from live_mascot_pipeline.prep import prep2d  # noqa: E402
from live_mascot_pipeline.prompt import build_prompt  # noqa: E402
from live_mascot_pipeline.templates import load_catalogue  # noqa: E402

cat = load_catalogue(__import__("pathlib").Path(CATALOGUE))
R = {"gpu": torch.cuda.get_device_name(0), "t2i": [], "prep": [], "shape": [], "assemble": [],
     "errors": []}
for d in ("t2i", "prep", "raw", "glb"):
    os.makedirs(f"{OUT}/{d}", exist_ok=True)


def save() -> None:
    with open(f"{OUT}/results.json", "w") as f:
        json.dump(R, f, indent=2)


def free() -> None:
    gc.collect()
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()


# TripoSG first, so a broken build fails before any GPU minutes are spent.
if not os.path.isdir(TRIPOSG):
    sh(f"git clone {TRIPOSG_REPO} {TRIPOSG}")
sh(f"git -C {TRIPOSG} checkout -q {TRIPOSG_COMMIT}")
# numpy pin has no wheels for Kaggle's Python; opencv-python clashes with headless; diso needs
# torch at build time; pymeshlab is GPL-3 and unused (MeshCleanup uses fast-simplification).
sh(f"grep -vE '^(numpy|opencv-python|diso|pymeshlab)\\b' {TRIPOSG}/requirements.txt "
   "> /kaggle/working/triposg-req.txt")
sh("pip install -q -r /kaggle/working/triposg-req.txt")
sh("TORCH_CUDA_ARCH_LIST=7.5 pip install -q --no-build-isolation diso")

# 1. Text to image + Prep2D
from live_mascot_pipeline.gpu import KleinTextToImage  # noqa: E402

t0 = time.time()
t2i = KleinTextToImage()
R["klein_load_s"] = round(time.time() - t0, 1)
preps = {}
for entry in cat.templates:
    for seed in cat.seeds:
        key = f"{entry.name}_{seed}"
        try:
            t0 = time.time()
            rgb = t2i(build_prompt(entry.subject, *entry.prompt_colours), seed)
            R["t2i"].append({"key": key, "s": round(time.time() - t0, 1), "ok": rgb is not None})
            if rgb is None:
                continue
            Image.fromarray(rgb).save(f"{OUT}/t2i/{key}.png")
            p = prep2d(rgb)
            Image.fromarray(p.rgba).save(f"{OUT}/prep/{key}.png")
            preps[key] = (entry, p)
            R["prep"].append({"key": key, "ok": True})
        except Exception as e:  # noqa: BLE001
            R["prep"].append({"key": key, "ok": False, "error": str(e)})
        save()
R["klein_peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
del t2i
free()

# 2. Shape from image + assemble
from live_mascot_pipeline.gpu import TripoSGShape  # noqa: E402

t0 = time.time()
shape = TripoSGShape(TRIPOSG)
R["triposg_load_s"] = round(time.time() - t0, 1)
for key, (entry, p) in preps.items():
    try:
        a = p.alpha
        # TripoSG keeps our alpha only if >= 1% of pixels sit in each of the lowest and highest
        # alpha bins; otherwise it would call rmbg_net, which is None by design.
        if min((a < 12.8).mean(), (a >= 243.2).mean()) < 0.01:
            R["shape"].append({"key": key, "skipped": "alpha fails TripoSG validity check"})
            continue
        t0 = time.time()
        raw = shape(f"{OUT}/prep/{key}.png", seed=42)
        secs = round(time.time() - t0, 1)
        if len(raw.faces) > 100_000:
            pts, tris = fast_simplification.simplify(
                raw.vertices.astype(np.float32), raw.faces.astype(np.int32), target_count=100_000)
            raw = trimesh.Trimesh(pts, tris, process=False)
        raw.export(f"{OUT}/raw/{key}.glb")
        R["shape"].append({"key": key, "s": secs, "faces_raw_saved": int(len(raw.faces)),
                           "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)})
        out = assemble(p, raw, name=entry.name, palette=entry.palette)
        with open(f"{OUT}/glb/{key}.glb", "wb") as f:
            f.write(out.glb)
        R["assemble"].append({"key": key, **out.report})
    except Exception:  # noqa: BLE001
        R["errors"].append({"key": key, "error": traceback.format_exc()})
    save()
print(json.dumps({k: len(v) if isinstance(v, list) else v for k, v in R.items()}, indent=2))
```

- [ ] **Step 3: Lint**

Run: `cd pipeline && uv run ruff check ../notebooks/kaggle/batch/batch.py ../scripts/kaggle_prepare.py`
Expected: `All checks passed!` (fix import order if Ruff reports `I001`: `uv run ruff check --fix ...`).

- [ ] **Step 4: Commit**

```bash
git add notebooks/kaggle/batch/batch.py scripts/kaggle_prepare.py .gitignore
git commit -m "feat(notebooks): Kaggle batch generating templates through the full pipeline"
```

---

### Task 15: `LICENSES.md` + licence gate

**Files:**
- Create: `LICENSES.md`
- Create: `pipeline/src/live_mascot_pipeline/licenses.py`
- Modify: `pipeline/src/live_mascot_pipeline/cli.py`
- Test: `pipeline/tests/test_licenses.py`

- [ ] **Step 1: Check each model card and repo licence before writing it down**

Open each URL and record the licence it states. This plan does not assume them.

| What | URL to check |
|---|---|
| FLUX.2 klein 4B weights | https://huggingface.co/black-forest-labs/FLUX.2-klein-4B |
| TripoSG code | https://github.com/VAST-AI-Research/TripoSG (LICENSE) |
| TripoSG weights | https://huggingface.co/VAST-AI/TripoSG |
| DINOv2 (inside the TripoSG weights) | https://github.com/facebookresearch/dinov2 (LICENSE) |
| diso | https://github.com/SarahWeiii/diso (LICENSE) |
| diffusers | https://github.com/huggingface/diffusers (LICENSE) |

If any one is non-commercial or not on the allowlist below, stop and report it. That is an ADR-level problem (ADR 0001 §7), not something to work around.

- [ ] **Step 2: Write `LICENSES.md`**

Use this structure. Fill the "Licence" column for model weights and the Kaggle-only rows with what Step 1 found:

```markdown
# Licences

live-mascot is MIT. This file lists every model weight and dependency the project uses, and
where it runs. CI fails if a shipped dependency's licence is not on the allowlist
(`pipeline/src/live_mascot_pipeline/licenses.py`).

Allowlist: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, 0BSD, PSF-2.0, MPL-2.0, Unlicense, HPND, MIT-CMU.
Never used: nvdiffrast (research-only), RMBG-1.4 (non-commercial), pymeshlab (GPL-3), diso (CC BY-NC 4.0; TripoSG's flash-decoder surface extraction, patched to scikit-image BSD-3 by `triposg_patch`), CC-BY-NC / Tencent / Stability weights.

## Model weights (maintainer's Kaggle batch and, later, the Space; never shipped to users)
| Model | Used for | Licence | Source |
|---|---|---|---|
| FLUX.2 klein 4B | TextToImage | (from Step 1) | huggingface.co/black-forest-labs/FLUX.2-klein-4B |
| TripoSG (incl. DINOv2 encoder) | ShapeFromImage | (from Step 1) | huggingface.co/VAST-AI/TripoSG |

## Runtime package (`packages/live-mascot`, shipped to users)
Generated by `pnpm licenses list --prod` in CI; peer dependencies `three` (MIT) and `react` (MIT) are the user's.

## Pipeline (`pipeline/`, runs on the laptop and Kaggle)
Checked from installed package metadata in CI: numpy, opencv-python-headless, pillow, trimesh, rtree, pydantic, scipy, fast-simplification, and their dependencies.

## Kaggle-only (installed in the notebook, not shipped)
| Package | Licence |
|---|---|
| diffusers | (from Step 1) |
| TripoSG code | (from Step 1) |
| diso | (from Step 1) |
| transformers, accelerate | Apache-2.0 |
```
Replace every "(from Step 1)" with the licence you read. The finished file contains no parenthesised placeholders.

- [ ] **Step 3: Write the failing test** (`pipeline/tests/test_licenses.py`)

```python
from live_mascot_pipeline.licenses import classify, scan_notebooks


def test_classify():
    assert classify("MIT") is True
    assert classify("Apache 2.0") is True
    assert classify("BSD-3-Clause AND 0BSD AND MIT") is True
    assert classify("GPL-3.0-or-later OR MIT") is True
    assert classify("GPL-3.0-only") is False
    assert classify("CC-BY-NC-4.0") is False
    assert classify("") is False


def test_scan_notebooks_flags_banned(tmp_path):
    nb = tmp_path / "nb.py"
    nb.write_text('sh("pip install nvdiffrast")\n')
    assert scan_notebooks(tmp_path) == [f"{nb}: installs nvdiffrast"]
    nb.write_text('sh("grep -vE \'^(numpy|pymeshlab)\\\\b\' req.txt")\n')  # excluding is fine
    assert scan_notebooks(tmp_path) == []
```

- [ ] **Step 4: Run it to see it fail**

Run: `cd pipeline && uv run pytest tests/test_licenses.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 5: Implement** (`pipeline/src/live_mascot_pipeline/licenses.py`)

```python
"""Licence allowlist gate (ADR 0001 §7)."""

from __future__ import annotations

import importlib.metadata as md
import json
import re
import shutil
import subprocess
from pathlib import Path

ALLOW = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSD", "ISC", "0BSD", "PSF-2.0",
         "MPL-2.0", "Unlicense", "HPND", "MIT-CMU"}
ALIASES = {
    "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0",
    "Apache Software License": "Apache-2.0", "Apache License, Version 2.0": "Apache-2.0",
    "MIT License": "MIT", "BSD License": "BSD", "3-Clause BSD License": "BSD-3-Clause",
    "Python Software Foundation License": "PSF-2.0", "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}
BANNED = ("nvdiffrast", "pymeshlab", "diso")


def classify(expr: str) -> bool:
    expr = expr.strip()
    if not expr:
        return False
    if expr in ALIASES:
        expr = ALIASES[expr]
    if " OR " in expr:
        return any(classify(p) for p in expr.strip("()").split(" OR "))
    parts = [p.strip("() ") for p in re.split(r"\s+(?:AND|WITH)\s+", expr)]
    return all(ALIASES.get(p, p) in ALLOW for p in parts if p)


def _python_licence(dist: md.Distribution) -> str:
    meta = dist.metadata
    expr = meta.get("License-Expression") or ""
    if expr:
        return expr
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or []
                   if c.startswith("License :: OSI Approved")]
    if classifiers:
        return " OR ".join(classifiers)
    lic = (meta.get("License") or "").strip()
    return lic if len(lic) < 60 else ""  # a whole licence text pasted in: unknown


def check_python() -> list[str]:
    bad = []
    for d in md.distributions():
        name = d.metadata["Name"]
        lic = _python_licence(d)
        if name.lower() in BANNED or not classify(lic):
            bad.append(f"python {name}: {lic or 'unknown licence'}")
    return sorted(set(bad))


def check_npm(repo: Path) -> list[str]:
    pnpm = shutil.which("pnpm")
    if not pnpm:
        return ["pnpm not found"]
    res = subprocess.run([pnpm, "--filter", "live-mascot", "licenses", "list", "--prod", "--json"],
                         cwd=repo, capture_output=True, text=True)
    if res.returncode != 0:
        return [f"pnpm licenses failed: {res.stderr.strip()}"]
    data = json.loads(res.stdout or "{}")
    return [f"npm {p['name']}: {lic}" for lic, pkgs in data.items() if not classify(lic)
            for p in pkgs]


def scan_notebooks(root: Path) -> list[str]:
    out = []
    for f in sorted(root.rglob("*.py")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if "pip install" not in line:
                continue
            for b in BANNED:
                if b in line:
                    out.append(f"{f}: installs {b}")
    return out
```

- [ ] **Step 6: Add the CLI command**

In `cli.py`, add `from . import licenses` and `from .finalize import REPO`, then:
```python
def _check_licenses(args: argparse.Namespace) -> int:
    # The spike notebook is the frozen record of the gate run (it installed pymeshlab for
    # TripoSG's simplify_mesh); only notebooks that produce shipped assets are scanned.
    problems = licenses.check_python() + licenses.scan_notebooks(REPO / "notebooks/kaggle/batch")
    if not args.skip_npm:
        problems += licenses.check_npm(REPO)
    for p in problems:
        print(f"FAIL {p}", file=sys.stderr)
    if not problems:
        print("licences ok")
    return 1 if problems else 0
```
Register:
```python
    lc = sub.add_parser("check-licenses", help="fail on a non-allowlisted licence (CI gate)")
    lc.add_argument("--skip-npm", action="store_true")
    lc.set_defaults(fn=_check_licenses)
```

- [ ] **Step 7: Run the tests, then the gate for real**

```bash
cd pipeline && uv run pytest -q && uv run ruff check .
uv run live-mascot-pipeline check-licenses
```
Expected: tests pass. The gate prints `licences ok`. If it reports a real dependency whose licence string is just unmapped (for example a permissive licence spelled differently), open that package's licence file. If it is truly permissive, add its exact string to `ALIASES`, with a comment naming the package and the date checked, and re-run. If it is not permissive, stop and report.

- [ ] **Step 8: Commit**

```bash
git add LICENSES.md pipeline/src/live_mascot_pipeline/licenses.py pipeline/src/live_mascot_pipeline/cli.py pipeline/tests/test_licenses.py
git commit -m "feat: LICENSES.md and a licence allowlist gate"
```

---

### Task 16: Run the batch and pick the 12 templates (needs Kanwar's OK to spend ~1.4 GPU hours, and his picks)

**Files:** Create: `templates/*.glb`, `templates/index.json`

- [ ] **Step 1: Ask Kanwar before pushing** (one question): "Run the template batch on Kaggle now? About 1.4 h of the 30 h weekly GPU quota."

- [ ] **Step 2: Upload the dataset and push the batch**

```bash
export PATH="$HOME/.local/bin:$PATH"
uv run --project pipeline python scripts/kaggle_prepare.py --kernel batch
kaggle datasets version -p dist/kaggle-pipeline --dir-mode zip -m "plan 3: assemble + catalogue"
kaggle datasets status kanwarkelide10/live-mascot-pipeline   # repeat until: ready
kaggle kernels push -p notebooks/kaggle/batch
```
Expected: `Kernel version 1 successfully pushed`.

- [ ] **Step 3: When it completes, pull the outputs**

```bash
kaggle kernels status kanwarkelide10/live-mascot-batch    # until KernelWorkerStatus.COMPLETE
kaggle kernels output kanwarkelide10/live-mascot-batch -p batch-out
python -c "import json; r=json.load(open('batch-out/out/results.json')); print({k: len(v) if isinstance(v, list) else v for k, v in r.items()})"
```
Expected: `assemble` has ≥ 24 entries (two thirds of 36) and `errors` is empty. If a whole stage failed, read `results.json` → `errors`, fix the cause, and re-run. A raw mesh in `batch-out/out/raw/` can be re-assembled locally with the `assemble` CLI (Task 9), no GPU needed.

- [ ] **Step 4: Make the contact sheet and choose**

```bash
cd pipeline && uv run live-mascot-pipeline preview ../batch-out/out/glb --out ../batch-out/sheet.png --size 220
```
Look at `batch-out/sheet.png` (Read tool) and the matching `batch-out/out/t2i/*.png`. For each name, pick the seed that is:
- recognisable from the side;
- two eyes on the face;
- region b where the reference has it;
- no plates under the feet, no eye dents.

Send Kanwar the sheet (SendUserFile) with a proposed pick per name and the reason for any name with no good seed. He confirms or changes picks. A name with no acceptable seed is re-run alone, with seeds 4–6 in a one-entry copy of the catalogue, before continuing.

- [ ] **Step 5: Pick each confirmed seed**

```bash
pnpm --filter live-mascot build
cd pipeline
uv run live-mascot-pipeline pick ../batch-out/out/glb blob 2 --templates ../templates
# ...one line per name, with the confirmed seed
uv run live-mascot-pipeline check-templates ../templates
node ../packages/live-mascot/bin/live-mascot.mjs validate ../templates/*.glb
```
Expected: `templates ok`; one `ok   ...glb` line per template; every file < 1,000,000 bytes.

- [ ] **Step 6: Commit**

```bash
git add templates/*.glb templates/index.json
git commit -m "feat(templates): first 12 templates generated with klein + TripoSG"
```

---

### Task 17: See the templates in the runtime

The preview is an approximation. This task checks the real engine: plush fuzz across the UV seam, the face on generated geometry, regions, and face ink that reads against the colour under the eyes (the penguin: navy body, white face patch, dark ink).

**Files:**
- Modify: `examples/vite-react/src/main.tsx`
- Modify: `examples/vite-react/package.json`

- [ ] **Step 1: Let the example load a template from the URL**

In `examples/vite-react/src/main.tsx`, inside `App()`, add as the first line:
```tsx
  const name = new URLSearchParams(location.search).get('name') ?? undefined;
```
and change the `<Mascot ...>` element to pass it, with an accessible label:
```tsx
      {show && <Mascot name={name} state={state} material={material} width={360} height={360} aria-label={name ? `${name} mascot` : 'Placeholder mascot'} onReady={setEngine} />}
```
In `examples/vite-react/package.json` `scripts`, add:
```json
    "mascots": "node -e \"const fs=require('fs');fs.mkdirSync('public/mascots',{recursive:true});for(const f of fs.readdirSync('../../templates').filter(f=>f.endsWith('.glb')))fs.copyFileSync('../../templates/'+f,'public/mascots/'+f)\""
```

- [ ] **Step 2: Typecheck and build**

```bash
pnpm --filter example-vite-react typecheck
pnpm --filter example-vite-react mascots
pnpm --filter example-vite-react build
```
Expected: no type errors; `examples/vite-react/dist/mascots/` holds 12 `.glb` files (Vite copies `public/`).

- [ ] **Step 3: Screenshot every template in headless Chrome**

Serve `examples/vite-react/dist` with `pnpm --filter example-vite-react exec vite preview --port 4173 --strictPort` (background). For each template, use Playwright (as in the Plan 2 demo check):
- open `http://localhost:4173/?name=<name>`;
- wait 4 s;
- screenshot in idle and in vinyl;
- collect console messages.

Expected for every template:
- the generated body renders, not the placeholder sphere;
- no `LM_CONTRACT_MISMATCH` / `LM_LOAD_FAILED` in the console;
- eyes and mouth sit on the face;
- the cream region sits where the reference has it;
- no visible seam in the fuzz on the front or sides;
- the face ink contrasts with the colour under the eyes (the penguin's face sits on its white patch, so its ink is dark; changed 2026-12-14, see the fix(runtime) commit).

Send Kanwar a contact sheet of the 12 screenshots. Any failure goes back to Task 16 (another seed) or, for an engine-side issue, into the task report as a finding.

- [ ] **Step 4: Commit**

```bash
git add examples/vite-react/src/main.tsx examples/vite-react/package.json
git commit -m "feat(example): ?name= loads a template from templates/"
```

---

### Task 18: CI

**Files:** Create: `.github/workflows/ci.yml`

- [ ] **Step 1: Write the workflow**

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

jobs:
  runtime:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - run: pnpm install --frozen-lockfile
      - run: pnpm -r typecheck
      - run: pnpm -r test
      - run: pnpm --filter live-mascot build
      - name: npm tarball holds no GLBs
        run: |
          cd packages/live-mascot
          pnpm pack --pack-destination /tmp/pack
          if tar -tzf /tmp/pack/*.tgz | grep -q '\.glb$'; then echo "GLB in npm tarball"; exit 1; fi

  pipeline:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - uses: astral-sh/setup-uv@v6
      - run: pnpm install --frozen-lockfile && pnpm --filter live-mascot build
      - run: uv sync --project pipeline
      - run: uv run ruff check . ../notebooks ../scripts
        working-directory: pipeline
      - run: uv run --project pipeline pytest pipeline -q

  templates:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - uses: astral-sh/setup-uv@v6
      - run: pnpm install --frozen-lockfile && pnpm --filter live-mascot build
      - run: node packages/live-mascot/bin/live-mascot.mjs validate templates/*.glb
      - run: uv run --project pipeline live-mascot-pipeline check-templates templates

  licences:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: pnpm }
      - uses: astral-sh/setup-uv@v6
      - run: pnpm install --frozen-lockfile
      - run: uv sync --project pipeline --no-dev
      - run: uv run --project pipeline --no-dev live-mascot-pipeline check-licenses
```
`pnpm/action-setup@v4` reads the pnpm version from `packageManager` in the root `package.json` (`pnpm@11.1.1`).

- [ ] **Step 2: Run each job's commands locally**

There is no GitHub remote yet (the repo name is still undecided), so the workflow cannot run in Actions. Run the same commands from the repo root and confirm each exits 0:
```bash
pnpm -r typecheck && pnpm -r test && pnpm --filter live-mascot build
cd packages/live-mascot && pnpm pack --pack-destination ../../dist/pack && tar -tzf ../../dist/pack/*.tgz | grep -c '\.glb$'; cd ../..
(cd pipeline && uv run ruff check . ../notebooks ../scripts)
uv run --project pipeline pytest pipeline -q
node packages/live-mascot/bin/live-mascot.mjs validate templates/*.glb
uv run --project pipeline live-mascot-pipeline check-templates templates
uv run --project pipeline live-mascot-pipeline check-licenses
```
Expected: every command succeeds; the `grep -c` prints `0`.

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/ci.yml
git commit -m "ci: runtime, pipeline, templates and licence jobs"
```

---

### Task 19: Record and hand off

**Files:**
- Modify: `docs/superpowers/plans/2026-12-10-roadmap.md`
- Modify (outside the repo): `~/product-hub/live-mascot-agent/knowledge/decisions-log.md`

- [ ] **Step 1: Roadmap.** Set Plan 3's status to `Done (branch feat/pipeline-templates)` and Plan 4's to `Ready to write`.

- [ ] **Step 2: Decisions log.** Append a dated entry:
- the 12 template names with their picked seeds;
- batch GPU minutes from `results.json`;
- template sizes (min/max bytes);
- the four decisions at the top of this plan;
- any template that needed a re-roll and why.

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/plans/2026-12-10-roadmap.md
git commit -m "docs: plan 3 done"
```

- [ ] **Step 4: Do not push or open a PR.** The GitHub repo doesn't exist yet. Report the branch, commit count, test counts and the template contact sheets to Kanwar.

---

## Acceptance (ADR 0001 criteria this plan closes)

- [ ] `pipeline/` stages exist behind the named interfaces (`Prep2D`, `MeshCleanup`, `RegionAndUV`, `EyeAnchors`, `ExportGLB`, `TextToImage`, `ShapeFromImage`). `ExportGLB → gltf-transform → validate` is the final sequence for every shipped file. UVs are cylindrical with the seam at −z. `_REGION` is front-projected.
- [ ] `templates/` holds ≥ 12 GLBs + `index.json`. CI validates every template after optimisation and fails on any error.
- [ ] The published npm tarball contains no `.glb` files (CI job `runtime`).
- [ ] `notebooks/kaggle/` runs the pipeline on a T4 with fp16 (klein; Z-Image excluded by the spike).
- [ ] `LICENSES.md` lists every model weight and dependency. CI fails on non-allowlisted licences. nvdiffrast, pymeshlab and diso are absent from every install line of the batch notebook (the spike notebook, kept as the gate's record, installed pymeshlab and produces nothing that ships).
- [ ] Every template renders in the real runtime with its face on the body, no contract warnings, and no visible seam from the front or sides (Task 17).
