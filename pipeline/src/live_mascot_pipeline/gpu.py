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
    so the input must carry its own alpha (the Prep2D cutout). diso (CC BY-NC 4.0) is patched
    out of the checkout before import (triposg_patch)."""

    def __init__(self, repo_dir: str, weights_dir: str = "/tmp/weights/TripoSG") -> None:
        import torch

        from .triposg_patch import apply as drop_diso

        drop_diso(repo_dir)  # diso is CC BY-NC 4.0; scikit-image marching cubes instead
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
