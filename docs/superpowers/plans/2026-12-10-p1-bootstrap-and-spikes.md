# Plan 1 — Repo bootstrap + generation spikes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the repo and the CPU half of the generation pipeline (matte, palette, eyes, inpaint, prompt, eye anchors), then run one Kaggle spike that answers ADR 0001's gating questions:
- Does Z-Image-Turbo or FLUX.2 klein 4B run on a T4 in fp16, and which looks better?
- Does TripoSG give a clean, single-body mascot from a flat cartoon?
- Do eye anchors land on the face?

**Architecture:** Python stage package `pipeline/` (uv), pure CPU functions with pytest tests that run on Kanwar's laptop. A Kaggle script kernel imports that package from a Kaggle dataset and runs only the GPU stages (text-to-image, TripoSG). Results come back as files. Kanwar scores the meshes in a local GLB viewer. TripoSG's built-in background remover (briaai/RMBG-1.4, **non-commercial**) is never loaded: we feed RGBA images so `prepare_image` takes its alpha path.

**Tech Stack:** Python ≥3.10, uv, Ruff, pytest, numpy, opencv-python-headless, Pillow, trimesh, rtree; Kaggle CLI; diffusers (`ZImagePipeline`, `Flux2KleinPipeline`); TripoSG (MIT); three.js 0.187 (viewer only).

**Source decisions:** `docs/architecture/decisions/0001-live-mascot-v1.md`, `docs/architecture/manifests/live-mascot-v1-scope-manifest.md`.

---

## File structure

| Path | Responsibility |
|---|---|
| `.gitignore`, `LICENSE`, `README.md`, `package.json`, `pnpm-workspace.yaml`, `tsconfig.base.json` | Repo root (monorepo shell; JS packages arrive in Plan 2) |
| `pipeline/pyproject.toml` | uv project, deps, ruff config |
| `pipeline/src/live_mascot_pipeline/__init__.py` | Package marker + version |
| `pipeline/src/live_mascot_pipeline/matte.py` | Flood-fill alpha on a plain background; RGBA + foreground bbox helpers |
| `pipeline/src/live_mascot_pipeline/palette.py` | 2-colour k-means palette + per-pixel region labels |
| `pipeline/src/live_mascot_pipeline/eyes.py` | Eye detection (dark blobs) + inpainting of dark facial marks |
| `pipeline/src/live_mascot_pipeline/prompt.py` | Text-to-image prompt template (front, centred, full body) |
| `pipeline/src/live_mascot_pipeline/anchors.py` | Raycast normalised 2D points onto a mesh from a front direction |
| `pipeline/src/live_mascot_pipeline/cli.py` | `anchor-check`: place eye markers on a spike GLB for visual scoring |
| `pipeline/tests/*.py` | pytest for every module above |
| `scripts/kaggle_prepare.py` | Build `dist/kaggle-pipeline/` dataset + write kernel metadata with the user's Kaggle username |
| `notebooks/kaggle/spike/spike.py` | GPU spike kernel |
| `prototypes/glb-viewer/index.html` | Drag-and-drop GLB viewer with axes for scoring |

---

### Task 1: Repo bootstrap

**Files:**
- Create: `.gitignore`, `LICENSE`, `README.md`, `package.json`, `pnpm-workspace.yaml`, `tsconfig.base.json`

- [ ] **Step 1: Init git**

Run (in `D:\live-mascot-agent`):
```bash
git init -b main
```
Expected: `Initialized empty Git repository`.

- [ ] **Step 2: Write `.gitignore`**

```gitignore
node_modules/
dist/
.venv/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
spike-out/
.env
.env.*
.kaggle/
kaggle.json
*.log
```

- [ ] **Step 3: Write `LICENSE` (MIT)**

```text
MIT License

Copyright (c) 2026 Kanwar Kelide

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 4: Write `README.md` (stub)**

```markdown
# live-mascot (working name)

Cute 3D mascots for your app that react to what it's doing: loading, error, success, your cursor.
All motion is written in code. Free, MIT, no API key.

Status: pre-release. Architecture: `docs/architecture/decisions/0001-live-mascot-v1.md`.
```

- [ ] **Step 5: Write `package.json`, `pnpm-workspace.yaml`, `tsconfig.base.json`**

`package.json`:
```json
{
  "name": "live-mascot-monorepo",
  "private": true,
  "packageManager": "pnpm@9.15.0",
  "scripts": {
    "test": "pnpm -r test",
    "build": "pnpm -r build",
    "typecheck": "pnpm -r typecheck"
  }
}
```
`pnpm-workspace.yaml`:
```yaml
packages:
  - "packages/*"
  - "apps/*"
  - "examples/*"
```
`tsconfig.base.json`:
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": false,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "declaration": true,
    "jsx": "react-jsx",
    "lib": ["ES2022", "DOM", "DOM.Iterable"]
  }
}
```

- [ ] **Step 6: First commit on main, then branch**

```bash
git add .gitignore LICENSE README.md package.json pnpm-workspace.yaml tsconfig.base.json docs prototypes .claude/skills/ip-as-logo skills-lock.json
git commit -m "chore: bootstrap repo with architecture docs and look-test prototype"
git checkout -b feat/generation-spike
```
Expected: one commit on `main`; now on `feat/generation-spike`. (No remote yet. The GitHub repo under KanwarKelide is created once the name is decided. Never push to main directly.)

---

### Task 2: Pipeline package skeleton

**Files:**
- Create: `pipeline/pyproject.toml`, `pipeline/src/live_mascot_pipeline/__init__.py`, `pipeline/tests/test_smoke.py`

- [ ] **Step 1: Write `pipeline/pyproject.toml`**

```toml
[project]
name = "live-mascot-pipeline"
version = "0.0.1"
description = "Generation stages for live-mascot (prompt/image -> contract GLB)"
requires-python = ">=3.10"
license = "MIT"
dependencies = [
  "numpy>=1.26",
  "opencv-python-headless>=4.9",
  "pillow>=10.0",
  "trimesh>=4.4",
  "rtree>=1.2",
]

[dependency-groups]
dev = ["pytest>=8.0", "ruff>=0.6"]

[project.scripts]
live-mascot-pipeline = "live_mascot_pipeline.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/live_mascot_pipeline"]

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Write `pipeline/src/live_mascot_pipeline/__init__.py`**

```python
"""Generation stages for live-mascot."""

__version__ = "0.0.1"
```

- [ ] **Step 3: Write the smoke test `pipeline/tests/test_smoke.py`**

```python
import live_mascot_pipeline


def test_version():
    assert live_mascot_pipeline.__version__ == "0.0.1"
```

- [ ] **Step 4: Install and run**

Run (in `pipeline/`): `uv sync && uv run pytest -q`
Expected: `1 passed`.

- [ ] **Step 5: Commit**

```bash
git add pipeline
git commit -m "chore(pipeline): add uv package skeleton"
```

---

### Task 3: Flood-fill matte

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/matte.py`
- Test: `pipeline/tests/test_matte.py`, `pipeline/tests/conftest.py`

- [ ] **Step 1: Write the shared synthetic-mascot fixture `pipeline/tests/conftest.py`**

```python
import cv2
import numpy as np
import pytest

ORANGE = (255, 148, 102)
CREAM = (255, 230, 207)
EYE = (30, 20, 18)


def draw_mascot(size: int = 256) -> np.ndarray:
    """White canvas, orange round body, cream belly, two dark eyes. RGB uint8."""
    img = np.full((size, size, 3), 255, np.uint8)
    c = size // 2
    cv2.circle(img, (c, c), int(size * 0.32), ORANGE, -1)
    cv2.ellipse(img, (c, int(c + size * 0.14)), (int(size * 0.17), int(size * 0.11)), 0, 0, 360,
                CREAM, -1)
    for dx in (-1, 1):
        cv2.ellipse(img, (int(c + dx * size * 0.1), int(c - size * 0.05)),
                    (int(size * 0.03), int(size * 0.045)), 0, 0, 360, EYE, -1)
    return img


@pytest.fixture
def mascot_rgb() -> np.ndarray:
    return draw_mascot()
```

- [ ] **Step 2: Write the failing test `pipeline/tests/test_matte.py`**

```python
import numpy as np
import pytest

from live_mascot_pipeline.matte import fg_bbox, flood_matte, to_rgba


def test_flood_matte_separates_subject(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    assert alpha.dtype == np.uint8
    assert alpha[0, 0] == 0 and alpha[-1, -1] == 0
    assert alpha[128, 128] == 255
    area = int((alpha > 0).sum())
    expected = np.pi * (256 * 0.32) ** 2
    assert abs(area - expected) / expected < 0.05


def test_eyes_and_belly_stay_opaque(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    assert alpha[int(128 - 256 * 0.05), int(128 - 256 * 0.1)] == 255  # left eye
    assert alpha[int(128 + 256 * 0.14), 128] == 255  # belly


def test_blank_image_raises():
    with pytest.raises(ValueError):
        flood_matte(np.full((32, 32, 3), 255, np.uint8))


def test_fg_bbox_and_rgba(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    x, y, w, h = fg_bbox(alpha)
    r = int(256 * 0.32)
    assert abs(x - (128 - r)) <= 2 and abs(w - 2 * r) <= 3
    assert abs(y - (128 - r)) <= 2 and abs(h - 2 * r) <= 3
    rgba = to_rgba(mascot_rgb, alpha)
    assert rgba.shape == (256, 256, 4) and rgba[0, 0, 3] == 0
```

- [ ] **Step 3: Run to verify it fails**

Run: `uv run pytest tests/test_matte.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'live_mascot_pipeline.matte'`.

- [ ] **Step 4: Implement `pipeline/src/live_mascot_pipeline/matte.py`**

```python
"""Alpha matte for a subject on a plain background, with no ML model.

Generated mascot images are rendered on plain white, so flood-filling from the four
corners separates background from subject. Regions enclosed by the subject (eyes, belly)
are never reached by the fill, so they stay opaque.
"""

from __future__ import annotations

import cv2
import numpy as np


def flood_matte(rgb: np.ndarray, tol: int = 12) -> np.ndarray:
    """Return a uint8 alpha (0 background / 255 subject) for an RGB uint8 image."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError("expected an RGB uint8 image")
    h, w = rgb.shape[:2]
    img = np.ascontiguousarray(rgb)
    mask = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8)
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if mask[y + 1, x + 1] == 0:
            cv2.floodFill(img, mask, (x, y), (0, 0, 0), (tol,) * 3, (tol,) * 3, flags)
    subject = (mask[1:-1, 1:-1] == 0).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(subject, connectivity=4)
    if n <= 1:
        raise ValueError("no subject found")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return np.where(labels == largest, 255, 0).astype(np.uint8)


def fg_bbox(alpha: np.ndarray) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the opaque region."""
    ys, xs = np.nonzero(alpha)
    if xs.size == 0:
        raise ValueError("empty alpha")
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    return x0, y0, x1 - x0 + 1, y1 - y0 + 1


def to_rgba(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return np.dstack([rgb, alpha]).astype(np.uint8)
```

- [ ] **Step 5: Run to verify it passes**

Run: `uv run pytest tests/test_matte.py -q`
Expected: `4 passed`.

- [ ] **Step 6: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/matte.py pipeline/tests/test_matte.py pipeline/tests/conftest.py
git commit -m "feat(pipeline): flood-fill matte for plain-background renders"
```

---

### Task 4: Two-colour palette + region labels

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/palette.py`
- Test: `pipeline/tests/test_palette.py`

- [ ] **Step 1: Write the failing test**

```python
import numpy as np

from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.palette import two_colour_palette

from .conftest import CREAM, ORANGE


def close(a, b, tol=12):
    return all(abs(int(x) - int(y)) <= tol for x, y in zip(a, b))


def test_palette_finds_body_and_belly(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    pal, labels = two_colour_palette(mascot_rgb, alpha)
    assert pal.shape == (2, 3)
    assert close(pal[0], ORANGE)  # a = larger region = body
    assert close(pal[1], CREAM)


def test_labels(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    _, labels = two_colour_palette(mascot_rgb, alpha)
    assert labels[0, 0] == -1  # background
    assert labels[128, 60] == 0  # body
    assert labels[int(128 + 256 * 0.14), 128] == 1  # belly
    assert labels[int(128 - 256 * 0.05), int(128 - 256 * 0.1)] == -1  # eye (dark) excluded


def test_single_colour_subject_duplicates():
    img = np.full((64, 64, 3), 255, np.uint8)
    img[16:48, 16:48] = (200, 50, 50)
    alpha = flood_matte(img)
    pal, labels = two_colour_palette(img, alpha)
    assert close(pal[0], (200, 50, 50)) and close(pal[1], (200, 50, 50))
    assert set(np.unique(labels)) <= {-1, 0, 1}
```

Also create `pipeline/tests/__init__.py` as an empty file, so `from .conftest import …` resolves.

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_palette.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'live_mascot_pipeline.palette'`.

- [ ] **Step 3: Implement `pipeline/src/live_mascot_pipeline/palette.py`**

```python
"""Snap a mascot image to two character colours (a = body, b = secondary)."""

from __future__ import annotations

import numpy as np


def luminance(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def two_colour_palette(
    rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0, iters: int = 12
) -> tuple[np.ndarray, np.ndarray]:
    """Return (palette uint8[2,3], labels int8[H,W]) with labels 0=a, 1=b, -1=bg/dark marks.

    Dark pixels (eyes, mouth) are excluded: they are facial marks the runtime redraws.
    Colour a is the larger cluster.
    """
    px_mask = (alpha > 0) & (luminance(rgb.astype(np.float32)) >= dark_thresh)
    pts = rgb[px_mask].astype(np.float32)
    labels = np.full(alpha.shape, -1, np.int8)
    if pts.shape[0] == 0:
        raise ValueError("no colour pixels in subject")
    c0 = np.median(pts, axis=0)
    c1 = pts[int(np.argmax(((pts - c0) ** 2).sum(1)))]
    centres = np.stack([c0, c1])
    assign = np.zeros(pts.shape[0], np.int64)
    for _ in range(iters):
        d = ((pts[:, None, :] - centres[None, :, :]) ** 2).sum(-1)
        assign = np.argmin(d, axis=1)
        for k in (0, 1):
            if np.any(assign == k):
                centres[k] = pts[assign == k].mean(0)
    counts = np.bincount(assign, minlength=2)
    if counts.min() < 0.02 * counts.sum():  # effectively one colour
        centres = np.stack([pts.mean(0), pts.mean(0)])
        assign = np.zeros_like(assign)
        counts = np.array([pts.shape[0], 0])
    order = np.argsort(-counts)  # larger cluster first
    remap = np.empty(2, np.int64)
    remap[order] = [0, 1]
    labels[px_mask] = remap[assign].astype(np.int8)
    return np.clip(np.rint(centres[order]), 0, 255).astype(np.uint8), labels
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_palette.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/palette.py pipeline/tests/test_palette.py pipeline/tests/__init__.py
git commit -m "feat(pipeline): two-colour palette and region labels"
```

---

### Task 5: Eye detection + inpainting

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/eyes.py`
- Test: `pipeline/tests/test_eyes.py`

- [ ] **Step 1: Write the failing test**

```python
import numpy as np
import pytest

from live_mascot_pipeline.eyes import find_eyes, inpaint_marks
from live_mascot_pipeline.matte import flood_matte
from live_mascot_pipeline.palette import luminance


def test_finds_two_eyes_left_to_right(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    eyes = find_eyes(mascot_rgb, alpha)
    assert len(eyes) == 2
    left, right = eyes
    assert left.u < 0.5 < right.u
    # synthetic eyes sit at x = 128 -/+ 25.6 px inside a bbox from 46 to 210 (w=164)
    assert abs(left.u - (128 - 25.6 - 46) / 164) < 0.03
    assert abs(left.v - (128 - 12.8 - 46) / 164) < 0.03
    assert 0.01 < left.radius < 0.08


def test_no_eyes_raises():
    img = np.full((64, 64, 3), 255, np.uint8)
    img[16:48, 16:48] = (200, 50, 50)
    with pytest.raises(ValueError, match="eyes"):
        find_eyes(img, flood_matte(img))


def test_inpaint_removes_dark_marks(mascot_rgb):
    alpha = flood_matte(mascot_rgb)
    out = inpaint_marks(mascot_rgb, alpha)
    lum = luminance(out.astype(np.float32))
    assert lum[alpha > 0].min() > 60
    assert np.array_equal(out[0, 0], mascot_rgb[0, 0])  # background untouched
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_eyes.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'live_mascot_pipeline.eyes'`.

- [ ] **Step 3: Implement `pipeline/src/live_mascot_pipeline/eyes.py`**

```python
"""Find the two eyes in a flat mascot image, then paint dark facial marks out.

Eye positions are returned normalised to the subject's bounding box (u from the left,
v from the top), so they can be raycast onto the 3D mesh's front projection.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .matte import fg_bbox
from .palette import luminance


@dataclass(frozen=True)
class Eye:
    u: float
    v: float
    radius: float  # normalised to bbox width


def _dark_mask(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float) -> np.ndarray:
    return ((alpha > 0) & (luminance(rgb.astype(np.float32)) < dark_thresh)).astype(np.uint8)


def find_eyes(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0) -> list[Eye]:
    x, y, w, h = fg_bbox(alpha)
    dark = _dark_mask(rgb, alpha, dark_thresh)
    n, _, stats, cents = cv2.connectedComponentsWithStats(dark, connectivity=8)
    area_total = float(w * h)
    cands = []
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cy = cents[i][1]
        if not (0.0005 * area_total <= area <= 0.05 * area_total):
            continue
        if cy > y + 0.75 * h:  # eyes are in the upper three quarters
            continue
        cands.append((area, cents[i]))
    if len(cands) < 2:
        raise ValueError("could not find two eyes")
    cands.sort(key=lambda c: -c[0])
    two = sorted(cands[:2], key=lambda c: c[1][0])
    eyes = []
    for area, (cx, cy) in two:
        eyes.append(Eye(u=(cx - x) / w, v=(cy - y) / h, radius=float(np.sqrt(area / np.pi)) / w))
    return eyes


def inpaint_marks(rgb: np.ndarray, alpha: np.ndarray, dark_thresh: float = 60.0) -> np.ndarray:
    """Paint over dark facial marks so the 3D model sees a clean body."""
    mask = _dark_mask(rgb, alpha, dark_thresh) * 255
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=1)
    mask[alpha == 0] = 0
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    out = cv2.inpaint(bgr, mask, 5, cv2.INPAINT_TELEA)
    out = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
    out[alpha == 0] = rgb[alpha == 0]
    return out
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_eyes.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/eyes.py pipeline/tests/test_eyes.py
git commit -m "feat(pipeline): eye detection and facial-mark inpainting"
```

---

### Task 6: Prompt template

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/prompt.py`
- Test: `pipeline/tests/test_prompt.py`

- [ ] **Step 1: Write the failing test**

```python
from live_mascot_pipeline.prompt import SPIKE_SUBJECTS, build_prompt


def test_prompt_frames_for_3d():
    p = build_prompt("round otter", "soft orange", "cream white").lower()
    for must in ("front view", "centered", "full body", "plain pure white background"):
        assert must in p
    for banned in ("lower-left", "lower left", "corner", "cropped", "logo", "icon"):
        assert banned not in p
    assert "round otter" in p and "soft orange" in p and "cream white" in p


def test_spike_subjects_cover_shapes():
    assert len(SPIKE_SUBJECTS) == 10
    assert any("ghost" in s for s in SPIKE_SUBJECTS)
    assert any("ears" in s for s in SPIKE_SUBJECTS)
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_prompt.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `pipeline/src/live_mascot_pipeline/prompt.py`**

```python
"""Text-to-image prompt for 3D-ready mascot references.

Reuses only the simplicity and colour rules of the ip-as-logo skill. Its lower-left,
cropped composition is deliberately absent: image-to-3D needs a centred, uncropped,
front-facing full body (ADR 0001).
"""

TEMPLATE = (
    "a cute chibi 3D character render of a {subject}, front view, centered, full body visible, "
    "standing upright, plain pure white background, soft even studio lighting, "
    "extremely simple rounded chunky shapes, thick soft forms, no thin parts, "
    "exactly two main body colours: {colour_a} and {colour_b}, "
    "two simple solid black oval eyes, tiny smile, no outlines, no text, no accessories"
)

SPIKE_SUBJECTS = [
    "round blob creature",
    "little ghost",
    "chibi cat with round ears",
    "chibi bear with round ears",
    "bunny with two rounded ears",
    "chubby penguin",
    "baby otter",
    "small round robot with a rounded antenna ball",
    "smiling cloud creature",
    "little frog",
]


def build_prompt(subject: str, colour_a: str = "soft orange", colour_b: str = "cream white") -> str:
    return TEMPLATE.format(subject=subject, colour_a=colour_a, colour_b=colour_b)
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_prompt.py -q`
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/prompt.py pipeline/tests/test_prompt.py
git commit -m "feat(pipeline): 3D-ready prompt template and spike subjects"
```

---

### Task 7: Eye anchors by raycast

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/anchors.py`
- Test: `pipeline/tests/test_anchors.py`

- [ ] **Step 1: Write the failing test**

```python
import numpy as np
import pytest
import trimesh

from live_mascot_pipeline.anchors import AXES, anchors_from_uv


@pytest.fixture
def sphere():
    return trimesh.creation.uv_sphere(radius=1.0, count=[48, 48])


def test_centre_hits_front(sphere):
    (pos, normal), = anchors_from_uv(sphere, [(0.5, 0.5)], front="+z")
    assert np.allclose(pos, [0, 0, 1], atol=0.03)
    assert np.allclose(normal, [0, 0, 1], atol=0.1)


def test_left_of_centre(sphere):
    (pos, _), = anchors_from_uv(sphere, [(0.25, 0.5)], front="+z")
    assert abs(pos[0] + 0.5) < 0.03
    assert abs(pos[2] - np.sqrt(0.75)) < 0.03


def test_other_front_axis(sphere):
    (pos, _), = anchors_from_uv(sphere, [(0.5, 0.5)], front="-x")
    assert np.allclose(pos, [-1, 0, 0], atol=0.03)


def test_miss_raises(sphere):
    with pytest.raises(ValueError, match="miss"):
        anchors_from_uv(sphere, [(0.01, 0.01)], front="+z")


def test_axes_table():
    assert set(AXES) == {"+x", "-x", "+z", "-z"}
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_anchors.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `pipeline/src/live_mascot_pipeline/anchors.py`**

```python
"""Place 2D feature points (normalised to the subject bbox) onto a mesh.

The front image and the mesh's front projection are assumed to share a bounding box:
u=0 is the subject's left edge as seen by the viewer, v=0 its top. Up is +y.
"""

from __future__ import annotations

import numpy as np
import trimesh

AXES = {
    "+z": np.array([0.0, 0.0, 1.0]),
    "-z": np.array([0.0, 0.0, -1.0]),
    "+x": np.array([1.0, 0.0, 0.0]),
    "-x": np.array([-1.0, 0.0, 0.0]),
}
UP = np.array([0.0, 1.0, 0.0])


def anchors_from_uv(
    mesh: trimesh.Trimesh, points_uv: list[tuple[float, float]], front: str = "+z"
) -> list[tuple[np.ndarray, np.ndarray]]:
    f = AXES[front]
    right = np.cross(UP, f)
    v = mesh.vertices
    pr, pu, pf = v @ right, v @ UP, v @ f
    rmin, rmax, umin, umax = pr.min(), pr.max(), pu.min(), pu.max()
    depth = pf.max() + 1.0
    origins, dirs = [], []
    for u, vv in points_uv:
        x = rmin + u * (rmax - rmin)
        y = umax - vv * (umax - umin)
        origins.append(x * right + y * UP + depth * f)
        dirs.append(-f)
    locs, ray_idx, tri_idx = mesh.ray.intersects_location(
        np.array(origins), np.array(dirs), multiple_hits=False
    )
    out: list[tuple[np.ndarray, np.ndarray] | None] = [None] * len(points_uv)
    for loc, r, t in zip(locs, ray_idx, tri_idx):
        out[int(r)] = (np.asarray(loc), np.asarray(mesh.face_normals[int(t)]))
    if any(o is None for o in out):
        raise ValueError("ray missed the mesh for at least one point")
    return out  # type: ignore[return-value]
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_anchors.py -q`
Expected: `5 passed`. If `rtree` fails to import on Windows, run `uv add rtree` again and confirm `uv run python -c "import rtree"` works.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/anchors.py pipeline/tests/test_anchors.py
git commit -m "feat(pipeline): raycast 2D feature points onto a mesh"
```

---

### Task 8: `anchor-check` CLI (visual eye placement on spike meshes)

**Files:**
- Create: `pipeline/src/live_mascot_pipeline/cli.py`
- Test: `pipeline/tests/test_cli.py`

- [ ] **Step 1: Write the failing test**

```python
import json

import trimesh

from live_mascot_pipeline.cli import main


def test_anchor_check_writes_marked_glb(tmp_path):
    mesh = trimesh.creation.uv_sphere(radius=1.0, count=[32, 32])
    glb = tmp_path / "m.glb"
    mesh.export(glb)
    meta = tmp_path / "m.json"
    meta.write_text(json.dumps({"eyes": [{"u": 0.35, "v": 0.4, "radius": 0.05},
                                          {"u": 0.65, "v": 0.4, "radius": 0.05}]}))
    out = tmp_path / "m.marked.glb"
    code = main(["anchor-check", str(glb), str(meta), "--front", "+z", "--out", str(out)])
    assert code == 0
    scene = trimesh.load(out)
    assert len(scene.geometry) == 3  # body + two eye markers
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_cli.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `pipeline/src/live_mascot_pipeline/cli.py`**

```python
"""Command line for local, CPU-only pipeline tools."""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import trimesh

from .anchors import AXES, anchors_from_uv


def _anchor_check(args: argparse.Namespace) -> int:
    loaded = trimesh.load(args.glb, force="mesh")
    meta = json.loads(open(args.meta, encoding="utf-8").read())
    pts = [(e["u"], e["v"]) for e in meta["eyes"]]
    hits = anchors_from_uv(loaded, pts, front=args.front)
    size = float(np.ptp(loaded.vertices, axis=0).max())
    scene = trimesh.Scene()
    scene.add_geometry(loaded, node_name="body")
    for i, ((pos, normal), eye) in enumerate(zip(hits, meta["eyes"])):
        r = max(eye["radius"] * size, 0.01 * size)
        marker = trimesh.creation.icosphere(subdivisions=2, radius=r)
        marker.apply_translation(pos + normal * r * 0.3)
        marker.visual.face_colors = [20, 20, 20, 255]
        scene.add_geometry(marker, node_name=f"eye_{i}")
    scene.export(args.out)
    print(f"wrote {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="live-mascot-pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("anchor-check", help="place eye markers on a mesh for visual scoring")
    a.add_argument("glb")
    a.add_argument("meta", help="JSON with eyes[{u,v,radius}] from the prep stage")
    a.add_argument("--front", choices=sorted(AXES), default="+z")
    a.add_argument("--out", required=True)
    a.set_defaults(fn=_anchor_check)
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run to verify it passes, then run everything + lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: all tests pass (18), `All checks passed!`.

- [ ] **Step 5: Commit**

```bash
git add pipeline/src/live_mascot_pipeline/cli.py pipeline/tests/test_cli.py
git commit -m "feat(pipeline): anchor-check CLI for visual eye placement"
```

---

### Task 9: GLB viewer for scoring

**Files:**
- Create: `prototypes/glb-viewer/index.html`

- [ ] **Step 1: Write the viewer**

```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GLB viewer</title>
<style>
  html,body{margin:0;height:100%;font:14px system-ui,sans-serif;background:#9cc9c1}
  #info{position:fixed;top:10px;left:10px;background:#fffc;padding:8px 12px;border-radius:10px;max-width:420px;white-space:pre-wrap}
  #drop{position:fixed;inset:0;display:grid;place-items:center;pointer-events:none;color:#0008;font-size:20px}
</style>
</head>
<body>
<div id="drop">Drop .glb files here (spike meshes or *.marked.glb)</div>
<div id="info">Axes: red +x, green +y, blue +z. Note which axis the face points along.</div>
<script type="importmap">
{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/"}}
</script>
<script type="module">
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color('#9cc9c1');
const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 100);
camera.position.set(0, 0.6, 3);
const controls = new OrbitControls(camera, renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffffff, 0x887766, 1.2));
const key = new THREE.DirectionalLight(0xffffff, 2); key.position.set(2, 3, 4); scene.add(key);
scene.add(new THREE.AxesHelper(1.2));
let current = null;
const info = document.getElementById('info');

function fit(obj) {
  const box = new THREE.Box3().setFromObject(obj);
  const size = box.getSize(new THREE.Vector3()).length();
  const centre = box.getCenter(new THREE.Vector3());
  obj.position.sub(centre);
  camera.position.set(0, size * 0.25, size * 1.4);
  controls.target.set(0, 0, 0);
  controls.update();
}

function show(file) {
  const url = URL.createObjectURL(file);
  new GLTFLoader().load(url, (g) => {
    if (current) scene.remove(current);
    current = g.scene;
    let tris = 0, meshes = 0;
    current.traverse((o) => {
      if (o.isMesh) {
        meshes++;
        tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
        if (!o.material || o.material.type === 'MeshBasicMaterial') o.material = new THREE.MeshStandardMaterial({ color: '#ff9466', roughness: 0.6 });
      }
    });
    fit(current);
    scene.add(current);
    info.textContent = `${file.name}\nmeshes: ${meshes}  triangles: ${Math.round(tris)}\nAxes: red +x, green +y, blue +z.`;
  });
}

addEventListener('dragover', (e) => e.preventDefault());
addEventListener('drop', (e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) show(f); });
function size() { renderer.setSize(innerWidth, innerHeight); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); }
addEventListener('resize', size); size();
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
</script>
</body>
</html>
```

- [ ] **Step 2: Manual check**

Open `prototypes/glb-viewer/index.html` in Chrome. Drop the `m.marked.glb` produced by running `uv run live-mascot-pipeline anchor-check` on any sphere export (or wait for spike outputs). Expected: an orange sphere with two dark markers on the +z side, plus visible axes.

- [ ] **Step 3: Commit**

```bash
git add prototypes/glb-viewer/index.html
git commit -m "chore: add local GLB viewer for spike scoring"
```

---

### Task 10: Kaggle dataset bundle + spike kernel

**Files:**
- Create: `scripts/kaggle_prepare.py`, `notebooks/kaggle/spike/spike.py`

- [ ] **Step 1: Write `scripts/kaggle_prepare.py`**

```python
"""Bundle pipeline/src as a Kaggle dataset and write kernel metadata for the spike.

Reads the Kaggle username from ~/.kaggle/kaggle.json (never copies the key).
Usage: uv run --project pipeline python scripts/kaggle_prepare.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    cred = Path.home() / ".kaggle" / "kaggle.json"
    user = json.loads(cred.read_text())["username"]
    ds = ROOT / "dist" / "kaggle-pipeline"
    if ds.exists():
        shutil.rmtree(ds)
    shutil.copytree(ROOT / "pipeline" / "src", ds / "src",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (ds / "dataset-metadata.json").write_text(json.dumps({
        "title": "live-mascot-pipeline",
        "id": f"{user}/live-mascot-pipeline",
        "licenses": [{"name": "other"}],
    }, indent=2))
    kernel = ROOT / "notebooks" / "kaggle" / "spike"
    (kernel / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{user}/live-mascot-spike",
        "title": "live-mascot-spike",
        "code_file": "spike.py",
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
    print(f"dataset at {ds}\nkernel metadata for {user}")


if __name__ == "__main__":
    main()
```

Add `notebooks/kaggle/spike/kernel-metadata.json` to `.gitignore` (it contains the Kaggle username):
```gitignore
notebooks/kaggle/*/kernel-metadata.json
```

- [ ] **Step 2: Write `notebooks/kaggle/spike/spike.py`**

```python
"""live-mascot generation spike (Kaggle T4). Answers ADR 0001's gates.

Outputs in /kaggle/working/out:
  t2i/<model>/<i>_<seed>.png      generated references
  prep/<model>/<i>_<seed>.png     RGBA, eyes painted out (TripoSG input)
  prep/<model>/<i>_<seed>.json    palette + eyes (u, v, radius)
  mesh/<model>/<i>.glb            TripoSG shape, simplified to 20k faces
  results.json                    timings, peak VRAM, NaN flags, mesh metrics, failures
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


def sh(cmd: str) -> None:
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


sh("pip install -q -U git+https://github.com/huggingface/diffusers transformers accelerate "
   "trimesh rtree opencv-python-headless pymeshlab scikit-image sentencepiece")

pkg = glob.glob("/kaggle/input/**/live_mascot_pipeline/__init__.py", recursive=True)
assert pkg, "pipeline dataset not mounted"
sys.path.insert(0, os.path.dirname(os.path.dirname(pkg[0])))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402

from live_mascot_pipeline.eyes import find_eyes, inpaint_marks  # noqa: E402
from live_mascot_pipeline.matte import flood_matte, to_rgba  # noqa: E402
from live_mascot_pipeline.palette import two_colour_palette  # noqa: E402
from live_mascot_pipeline.prompt import SPIKE_SUBJECTS, build_prompt  # noqa: E402

R = {"gpu": torch.cuda.get_device_name(0), "t2i": {}, "prep": {}, "mesh": {}}
SEEDS = [1, 2]
MESH_SUBJECTS = [0, 1, 2, 3, 4]  # blob, ghost, cat, bear, bunny


def save_results() -> None:
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/results.json", "w") as f:
        json.dump(R, f, indent=2)


def free() -> None:
    gc.collect()
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()


def run_t2i(name: str, load) -> None:
    rec = {"images": [], "errors": []}
    R["t2i"][name] = rec
    try:
        t0 = time.time()
        pipe, kwargs = load()
        rec["load_s"] = round(time.time() - t0, 1)
        os.makedirs(f"{OUT}/t2i/{name}", exist_ok=True)
        for i, subject in enumerate(SPIKE_SUBJECTS):
            for seed in SEEDS:
                t0 = time.time()
                img = pipe(prompt=build_prompt(subject), height=1024, width=1024,
                           generator=torch.Generator("cuda").manual_seed(seed), **kwargs).images[0]
                arr = np.asarray(img)
                rec["images"].append({
                    "i": i, "seed": seed, "s": round(time.time() - t0, 1),
                    "black_or_nan": bool(arr.max() < 8),
                })
                img.save(f"{OUT}/t2i/{name}/{i}_{seed}.png")
                save_results()
        rec["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
        del pipe
    except Exception:
        rec["errors"].append(traceback.format_exc())
    free()
    save_results()


def load_zimage():
    from diffusers import ZImagePipeline
    pipe = ZImagePipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", torch_dtype=torch.float16)
    pipe.vae.to(torch.float32)  # fp16 VAE NaNs reported; T4 has no native bf16
    pipe.enable_model_cpu_offload()
    return pipe, {"num_inference_steps": 9, "guidance_scale": 0.0}


def load_klein():
    from diffusers import Flux2KleinPipeline
    pipe = Flux2KleinPipeline.from_pretrained("black-forest-labs/FLUX.2-klein-4B",
                                              torch_dtype=torch.float16)
    pipe.enable_model_cpu_offload()
    return pipe, {"num_inference_steps": 4, "guidance_scale": 1.0}


def run_prep(name: str) -> None:
    rec = {"ok": 0, "fail": []}
    R["prep"][name] = rec
    os.makedirs(f"{OUT}/prep/{name}", exist_ok=True)
    for path in sorted(glob.glob(f"{OUT}/t2i/{name}/*.png")):
        stem = os.path.splitext(os.path.basename(path))[0]
        try:
            rgb = np.asarray(Image.open(path).convert("RGB"))
            alpha = flood_matte(rgb)
            pal, _ = two_colour_palette(rgb, alpha)
            eyes = find_eyes(rgb, alpha)
            clean = inpaint_marks(rgb, alpha)
            Image.fromarray(to_rgba(clean, alpha)).save(f"{OUT}/prep/{name}/{stem}.png")
            with open(f"{OUT}/prep/{name}/{stem}.json", "w") as f:
                json.dump({"palette": pal.tolist(),
                           "eyes": [e.__dict__ for e in eyes]}, f)
            rec["ok"] += 1
        except Exception as e:  # noqa: BLE001
            rec["fail"].append({"img": stem, "error": str(e)})
    save_results()


def run_mesh(name: str) -> None:
    rec = {"assets": [], "errors": []}
    R["mesh"][name] = rec
    try:
        if not os.path.isdir("/kaggle/working/TripoSG"):
            sh("git clone --depth 1 https://github.com/VAST-AI-Research/TripoSG.git "
               "/kaggle/working/TripoSG")
            sh("pip install -q -r /kaggle/working/TripoSG/requirements.txt")
        sys.path.insert(0, "/kaggle/working/TripoSG")
        sys.path.insert(0, "/kaggle/working/TripoSG/scripts")
        import trimesh
        from huggingface_hub import snapshot_download
        from image_process import prepare_image
        from inference_triposg import simplify_mesh
        from triposg.pipelines.pipeline_triposg import TripoSGPipeline

        wdir = "/kaggle/working/weights/TripoSG"
        snapshot_download(repo_id="VAST-AI/TripoSG", local_dir=wdir)  # RMBG-1.4 never downloaded
        pipe = TripoSGPipeline.from_pretrained(wdir).to("cuda", torch.float16)
        os.makedirs(f"{OUT}/mesh/{name}", exist_ok=True)
        for i in MESH_SUBJECTS:
            src = f"{OUT}/prep/{name}/{i}_{SEEDS[0]}.png"
            if not os.path.exists(src):
                rec["assets"].append({"i": i, "skipped": "no prep output"})
                continue
            free()
            t0 = time.time()
            img = prepare_image(src, bg_color=np.array([1.0, 1.0, 1.0]), rmbg_net=None)
            out = pipe(image=img, generator=torch.Generator("cuda").manual_seed(42),
                       num_inference_steps=50, guidance_scale=7.0).samples[0]
            mesh = trimesh.Trimesh(out[0].astype(np.float32), np.ascontiguousarray(out[1]))
            secs = round(time.time() - t0, 1)
            parts = mesh.split(only_watertight=False)
            simple = simplify_mesh(mesh, 20000)
            simple.export(f"{OUT}/mesh/{name}/{i}.glb")
            rec["assets"].append({
                "i": i, "s": secs,
                "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
                "faces_raw": int(len(mesh.faces)), "faces": int(len(simple.faces)),
                "watertight": bool(mesh.is_watertight), "components": len(parts),
                "largest_component_share": round(max(len(p.faces) for p in parts) / len(mesh.faces), 3),
            })
            save_results()
        del pipe
    except Exception:
        rec["errors"].append(traceback.format_exc())
    free()
    save_results()


run_t2i("zimage", load_zimage)
run_t2i("klein", load_klein)
for model in ("zimage", "klein"):
    run_prep(model)
for model in ("zimage", "klein"):
    run_mesh(model)
print(json.dumps(R, indent=2))
```

- [ ] **Step 3: Lint the new Python**

Run: `uv run --project pipeline ruff check scripts notebooks`
Expected: `All checks passed!`. Fix anything reported.

- [ ] **Step 4: Commit**

```bash
git add scripts/kaggle_prepare.py notebooks/kaggle/spike/spike.py .gitignore
git commit -m "feat: Kaggle spike kernel for T2I, prep and TripoSG"
```

---

### Task 11: Run the spike (Kanwar, on Kaggle) and record the gate

This task needs Kanwar's Kaggle account. The agent prepares the commands; Kanwar runs them.

- [ ] **Step 1: One-time Kaggle setup (Kanwar)**

- Kaggle account with phone verification (needed for GPU and internet).
- Create an API token at kaggle.com → Settings → API → "Create New Token". Save `kaggle.json` to `C:\Users\User\.kaggle\kaggle.json`.
- Install the CLI: `uv tool install kaggle`.
- Accept the FLUX.2 klein 4B model terms on Hugging Face if the card is gated. If it is gated, add `HF_TOKEN` as a Kaggle secret and call `huggingface_hub.login` from it at the top of `spike.py`; record that change in a commit.

- [ ] **Step 2: Bundle and push**

```bash
uv run --project pipeline python scripts/kaggle_prepare.py
kaggle datasets create -p dist/kaggle-pipeline --dir-mode zip
kaggle kernels push -p notebooks/kaggle/spike
```
Expected: `Kernel version 1 successfully pushed`. On later runs, use `kaggle datasets version -p dist/kaggle-pipeline --dir-mode zip -m "update"` instead of `create`.

- [ ] **Step 3: Wait, then pull outputs**

```bash
kaggle kernels status <user>/live-mascot-spike
kaggle kernels output <user>/live-mascot-spike -p spike-out
```
Expected: `spike-out/out/results.json` and the `t2i/`, `prep/`, `mesh/` folders.

- [ ] **Step 4: Score locally**

1. Open the PNGs in `spike-out/out/t2i/*`. Score each model on single character, centred, white background, 3D-render look, two clear eyes.
2. Drop each `spike-out/out/mesh/<model>/<i>.glb` into `prototypes/glb-viewer/index.html`. Note which axis the face points along (`+z`, `-z`, `+x`, `-x`).
3. For each mesh, run:
   ```bash
   uv run --project pipeline live-mascot-pipeline anchor-check spike-out/out/mesh/<model>/<i>.glb spike-out/out/prep/<model>/<i>_1.json --front <axis> --out spike-out/out/mesh/<model>/<i>.marked.glb
   ```
   Drop the `.marked.glb` into the viewer. Expected: both markers sit on the face where the eyes were.

- [ ] **Step 5: Apply the gate (from ADR 0001) and record it**

Pass when **all** of these hold:
- At least one T2I model produced no black/NaN images in fp16 on the T4.
- Prep succeeded on ≥ 80% of that model's images.
- TripoSG: ≥ 4 of 5 meshes are recognisable from the side, with `largest_component_share ≥ 0.95`.
- Eye markers land on the face for ≥ 4 of 5.

Append a dated entry to `~/product-hub/live-mascot-agent/knowledge/decisions-log.md` covering:
- the chosen T2I model and its seconds per image;
- TripoSG seconds and peak VRAM;
- the front axis;
- pass or fail per criterion;
- the decision: proceed to Plan 3, or (on fail) write a new ADR for the SDF fallback.

Commit `results.json` (not the images) under `docs/spikes/2026-12-spike-results.json`:
```bash
mkdir -p docs/spikes && cp spike-out/out/results.json docs/spikes/2026-12-spike-results.json
git add docs/spikes/2026-12-spike-results.json
git commit -m "docs: record generation spike results"
```
