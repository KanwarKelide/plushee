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


sh("pip install -q -U diffusers==0.42.1 transformers accelerate "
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

R = {"gpu": torch.cuda.get_device_name(0), "triposg_install": {}, "t2i": {}, "prep": {},
     "mesh": {}}
TRIPOSG = "/kaggle/working/TripoSG"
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


def install_triposg() -> None:
    """Clone + install TripoSG before any GPU work, so a broken build shows up first."""
    rec = R["triposg_install"]
    try:
        t0 = time.time()
        if not os.path.isdir(TRIPOSG):
            sh(f"git clone --depth 1 https://github.com/VAST-AI-Research/TripoSG.git {TRIPOSG}")
        # requirements.txt pins numpy==1.22.3 (no wheels for Kaggle's Python >= 3.11) and
        # lists opencv-python (clashes with headless) and diso (sdist whose setup.py imports
        # torch, so it fails under pip's build isolation). Install the rest, then diso alone.
        sh(f"grep -vE '^(numpy|opencv-python|diso)\\b' {TRIPOSG}/requirements.txt "
           "> /kaggle/working/triposg-req.txt")
        sh("pip install -q -r /kaggle/working/triposg-req.txt")
        sh("TORCH_CUDA_ARCH_LIST=7.5 pip install -q --no-build-isolation diso")
        rec["ok"] = True
        rec["s"] = round(time.time() - t0, 1)
    except Exception:
        rec["ok"] = False
        rec["error"] = traceback.format_exc()
    save_results()


def run_t2i(name: str, load) -> None:
    rec = {"images": [], "errors": []}
    R["t2i"][name] = rec
    try:
        t0 = time.time()
        pipe, kwargs = load()
        rec["load_s"] = round(time.time() - t0, 1)
        os.makedirs(f"{OUT}/t2i/{name}", exist_ok=True)
        jobs = [(i, subject, seed) for i, subject in enumerate(SPIKE_SUBJECTS) for seed in SEEDS]
        for n, (i, subject, seed) in enumerate(jobs):
            t0 = time.time()
            # output_type="np" keeps the float image so NaNs are visible (PIL would hide them).
            f = pipe(prompt=build_prompt(subject), height=1024, width=1024, output_type="np",
                     generator=torch.Generator("cuda").manual_seed(seed), **kwargs).images[0]
            has_nan = bool(np.isnan(f).any())
            arr = (np.nan_to_num(f, nan=0.0).clip(0, 1) * 255).round().astype(np.uint8)
            bad = has_nan or bool(arr.max() < 8)
            rec["images"].append({
                "i": i, "seed": seed, "s": round(time.time() - t0, 1),
                "nan": has_nan, "black_or_nan": bad,
            })
            Image.fromarray(arr).save(f"{OUT}/t2i/{name}/{i}_{seed}.png")
            save_results()
            if n == 0 and bad:
                rec["early_stop"] = "fp16 black/NaN on first image"
                break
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
        if not R["triposg_install"].get("ok"):
            rec["skipped"] = "TripoSG install failed"
            save_results()
            return
        sys.path.insert(0, TRIPOSG)
        sys.path.insert(0, f"{TRIPOSG}/scripts")
        import diffusers.models.normalization as dn
        if not hasattr(dn, "LayerNorm"):  # removed in diffusers 0.43; TripoSG still imports it
            dn.LayerNorm = torch.nn.LayerNorm  # the alias diffusers used for torch >= 2.1
        import trimesh

        # diffusers >= 0.42 loads a repo's custom component classes only if they are already
        # imported; TripoSG's model_index.json names these three modules.
        import triposg.models.autoencoders.autoencoder_kl_triposg  # noqa: F401
        import triposg.models.transformers.triposg_transformer  # noqa: F401
        import triposg.schedulers.scheduling_rectified_flow  # noqa: F401
        from huggingface_hub import snapshot_download
        from image_process import prepare_image
        from inference_triposg import simplify_mesh
        from triposg.pipelines.pipeline_triposg import TripoSGPipeline

        wdir = "/tmp/weights/TripoSG"  # outside /kaggle/working so 3.3 GB is not saved as output
        # RMBG-1.4 (non-commercial) is never downloaded or constructed: rmbg_net stays None.
        snapshot_download(repo_id="VAST-AI/TripoSG", local_dir=wdir)
        pipe = TripoSGPipeline.from_pretrained(wdir).to("cuda", torch.float16)
        os.makedirs(f"{OUT}/mesh/{name}", exist_ok=True)
        for i in MESH_SUBJECTS:
            src = f"{OUT}/prep/{name}/{i}_{SEEDS[0]}.png"
            if not os.path.exists(src):
                rec["assets"].append({"i": i, "skipped": "no prep output"})
                continue
            # TripoSG's load_image keeps our alpha only if >= 1% of pixels fall in each of the
            # lowest and highest of 20 alpha bins; otherwise it calls rmbg_net (None) on the RGB.
            a = np.asarray(Image.open(src))[..., 3]
            if min((a < 12.8).mean(), (a >= 243.2).mean()) < 0.01:
                rec["assets"].append({"i": i, "skipped": "alpha fails TripoSG validity check"})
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
                "largest_component_share": round(
                    max(len(p.faces) for p in parts) / len(mesh.faces), 3),
            })
            save_results()
        del pipe
    except Exception:
        rec["errors"].append(traceback.format_exc())
    free()
    save_results()


install_triposg()
# Run 1 (11 Dec): Z-Image-Turbo gave NaN on its first image in fp16 on the T4 (load 299 s,
# 12.9 GB peak), as the risk note predicted. Skipped from run 2 on; its result is kept.
R["t2i"]["zimage"] = {"skipped": "run 1: fp16 NaN on first image on T4 (load 299 s, 12.94 GB)"}
run_t2i("klein", load_klein)
run_prep("klein")
run_mesh("klein")
print(json.dumps(R, indent=2))
