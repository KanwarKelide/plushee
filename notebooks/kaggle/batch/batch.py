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
# numpy pin has no wheels for Kaggle's Python; opencv-python clashes with headless; diso is
# CC BY-NC 4.0 (TripoSGShape patches it out for scikit-image); pymeshlab is GPL-3 and unused.
sh(f"grep -vE '^(numpy|opencv-python|diso|pymeshlab)\\b' {TRIPOSG}/requirements.txt "
   "> /kaggle/working/triposg-req.txt")
sh("pip install -q -r /kaggle/working/triposg-req.txt")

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
            rgb = t2i(build_prompt(entry.subject, *entry.prompt_colours,
                                   accessories=entry.accessories), seed)
            R["t2i"].append({"key": key, "s": round(time.time() - t0, 1), "ok": rgb is not None})
            if rgb is None:
                continue
            Image.fromarray(rgb).save(f"{OUT}/t2i/{key}.png")
            p = prep2d(rgb, matte=entry.matte)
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
        out = assemble(p, raw, name=entry.name, palette=entry.palette,
                       wrap=entry.accessories)
        with open(f"{OUT}/glb/{key}.glb", "wb") as f:
            f.write(out.glb)
        R["assemble"].append({"key": key, **out.report})
    except Exception:  # noqa: BLE001
        R["errors"].append({"key": key, "error": traceback.format_exc()})
    save()
print(json.dumps({k: len(v) if isinstance(v, list) else v for k, v in R.items()}, indent=2))
