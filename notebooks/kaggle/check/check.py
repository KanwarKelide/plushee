"""live-mascot diso-removal check (Kaggle T4, ~10 GPU min).

Re-runs TripoSG with diso patched out (live_mascot_pipeline.triposg_patch) on three spike
cutouts, same seed (42) as the gate run, and compares each mesh with the gate's diso mesh.
Inputs (in the pipeline dataset, check/): <i>_1.png cutouts and <i>.glb gate meshes.
Output: /kaggle/working/out/{check.json, <i>.glb}.
"""

import glob
import json
import os
import resource
import subprocess
import sys
import time

OUT = "/kaggle/working/out"
TRIPOSG = "/kaggle/working/TripoSG"


def sh(cmd: str) -> None:
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)


sh("pip install -q -U diffusers==0.42.1 transformers accelerate trimesh rtree "
   "opencv-python-headless scikit-image pydantic scipy fast-simplification")
pkg = glob.glob("/kaggle/input/**/live_mascot_pipeline/__init__.py", recursive=True)
assert pkg, "pipeline dataset not mounted"
sys.path.insert(0, os.path.dirname(os.path.dirname(pkg[0])))
_check = glob.glob("/kaggle/input/**/check/0_1.png", recursive=True)
assert _check, "dataset has no check/: run kaggle_prepare.py --kernel check, then version it"
CHECK = os.path.dirname(_check[0])

from live_mascot_pipeline.gpu import TRIPOSG_COMMIT, TRIPOSG_REPO, TripoSGShape  # noqa: E402

if not os.path.isdir(TRIPOSG):
    sh(f"git clone {TRIPOSG_REPO} {TRIPOSG}")
sh(f"git -C {TRIPOSG} checkout -q {TRIPOSG_COMMIT}")
sh(f"grep -vE '^(numpy|opencv-python|diso|pymeshlab)\\b' {TRIPOSG}/requirements.txt "
   "> /kaggle/working/triposg-req.txt")
sh("pip install -q -r /kaggle/working/triposg-req.txt")

import fast_simplification  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import trimesh  # noqa: E402

os.makedirs(OUT, exist_ok=True)
R = {"gpu": torch.cuda.get_device_name(0), "diso_importable": True, "meshes": []}
try:
    import diso  # noqa: F401
except ImportError:
    R["diso_importable"] = False

t0 = time.time()
shape = TripoSGShape(TRIPOSG)
R["load_s"] = round(time.time() - t0, 1)
R["patched"] = "masked_marching_cubes" in open(f"{TRIPOSG}/triposg/inference_utils.py").read()


def nearest(a: trimesh.Trimesh, pts: np.ndarray) -> np.ndarray:
    return np.abs(trimesh.proximity.closest_point(a, pts)[1])


for i in (0, 2, 3):
    row = {"i": i}
    try:
        t0 = time.time()
        raw = shape(f"{CHECK}/{i}_1.png", seed=42)
        row["s"] = round(time.time() - t0, 1)
        row["faces_raw"] = len(raw.faces)
        v, f = fast_simplification.simplify(raw.vertices, raw.faces, target_count=20000)
        new = trimesh.Trimesh(v, f)
        new.export(f"{OUT}/{i}.glb")
        ref = trimesh.load(f"{CHECK}/{i}.glb", force="mesh")
        h = float(ref.extents[1])
        pa, pb = new.sample(20000, seed=1), ref.sample(20000, seed=1)
        d1, d2 = nearest(ref, pa), nearest(new, pb)
        row.update({
            "height_ref": round(h, 4), "height_new": round(float(new.extents[1]), 4),
            "chamfer_mean_pct_h": round(100 * float((d1.mean() + d2.mean()) / 2) / h, 3),
            "hausdorff_p99_pct_h": round(100 * float(max(np.percentile(d1, 99),
                                                         np.percentile(d2, 99))) / h, 3),
            "watertight": bool(new.is_watertight),
        })
    except Exception as e:  # noqa: BLE001
        import traceback

        row["error"] = f"{e}\n{traceback.format_exc()[-1500:]}"
    R["meshes"].append(row)
    print(json.dumps(row), flush=True)
    torch.cuda.empty_cache()

R["peak_rss_gb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)
R["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
with open(f"{OUT}/check.json", "w") as f:
    json.dump(R, f, indent=2)
print(json.dumps(R, indent=2))
