"""Last pipeline stages: gltf-transform optimize (no compression), then the canonical validator.

Compression is not part of contract v1 (ADR 0001 Revision): --compress false. The pipeline
already decimated, so --simplify false. The validator is the TypeScript one in
packages/plushee, so the package must be built (pnpm --filter plushee build).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
GLTF_TRANSFORM = "@gltf-transform/cli@4.5.1"
VALIDATOR = REPO / "packages" / "plushee" / "bin" / "plushee.mjs"


class FinalizeError(RuntimeError):
    pass


def _tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise FinalizeError(f"{name} not found on PATH")
    return path


def finalize(src: Path, dest: Path) -> str:
    """Optimise src into dest and validate dest. Returns the validator's output."""
    if not (REPO / "packages" / "plushee" / "dist").is_dir():
        raise FinalizeError("build the runtime first: pnpm --filter plushee build")
    dest.parent.mkdir(parents=True, exist_ok=True)
    opt = subprocess.run(
        [_tool("npx"), "--yes", GLTF_TRANSFORM, "optimize", str(src), str(dest),
         "--compress", "false", "--texture-compress", "false", "--simplify", "false"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if opt.returncode != 0:
        raise FinalizeError(f"gltf-transform failed:\n{opt.stdout}\n{opt.stderr}")
    val = subprocess.run([_tool("node"), str(VALIDATOR), "validate", str(dest)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if val.returncode != 0:
        raise FinalizeError(f"{val.stdout}{val.stderr}")
    return val.stdout
