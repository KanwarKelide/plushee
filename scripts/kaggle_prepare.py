"""Bundle pipeline/src as a Kaggle dataset and write kernel metadata (spike or batch).

Gets the Kaggle username from KAGGLE_USERNAME, else ~/.kaggle/kaggle.json, else the
Kaggle CLI (`kaggle config view`, which resolves it from an API token in
~/.kaggle/access_token). Never reads or copies a key or token.
Usage: uv run --project pipeline python scripts/kaggle_prepare.py [--kernel spike|batch|check]
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def kaggle_username() -> str:
    if os.environ.get("KAGGLE_USERNAME"):
        return os.environ["KAGGLE_USERNAME"]
    cred = Path.home() / ".kaggle" / "kaggle.json"
    if cred.exists():
        return json.loads(cred.read_text())["username"]
    out = subprocess.run(["kaggle", "config", "view"], capture_output=True, text=True).stdout
    m = re.search(r"^- username: (\S+)$", out, re.M)
    if not m or m.group(1) == "None":
        raise SystemExit("No Kaggle username: set KAGGLE_USERNAME or log in with the Kaggle CLI")
    return m.group(1)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", choices=["spike", "batch", "check"], default="spike")
    kernel_name = ap.parse_args().kernel
    user = kaggle_username()
    ds = ROOT / "dist" / "kaggle-pipeline"
    if ds.exists():
        shutil.rmtree(ds)
    shutil.copytree(ROOT / "pipeline" / "src", ds / "src",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "templates" / "catalogue.json", ds / "catalogue.json")
    if kernel_name == "check":  # gate-run cutouts and diso meshes, for the diso-removal check
        (ds / "check").mkdir()
        for i in (0, 2, 3):
            shutil.copy(ROOT / "spike-out2" / "out" / "prep" / "klein" / f"{i}_1.png", ds / "check")
            shutil.copy(ROOT / "spike-out2" / "out" / "mesh" / "klein" / f"{i}.glb", ds / "check")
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


if __name__ == "__main__":
    main()
