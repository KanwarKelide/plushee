"""Assemble PNG frames into a looping GIF.

The dev laptop's ffmpeg is unusable, Pillow is already in the pipeline env.

uv run --project pipeline python scripts/make_gif.py hero-frames docs/hero.gif
    --fps 20 [--width 720] [--colours 128]
"""

import argparse
from pathlib import Path

from PIL import Image


def make_gif(
    frames: list[Path], out: Path, fps: int, width: int | None = None, colours: int = 128
) -> int:
    if not frames:
        raise ValueError("no frames")
    imgs = [Image.open(f).convert("RGB") for f in frames]
    if width and imgs[0].width != width:
        h = round(imgs[0].height * width / imgs[0].width)
        imgs = [im.resize((width, h), Image.Resampling.LANCZOS) for im in imgs]
    # One palette from a strip of sampled frames: stable colours frame to frame, so no flicker.
    step = max(1, len(imgs) // 8)
    sample = imgs[::step]
    strip = Image.new("RGB", (imgs[0].width, imgs[0].height * len(sample)))
    for i, im in enumerate(sample):
        strip.paste(im, (0, i * im.height))
    pal = strip.quantize(colours, method=Image.Quantize.MEDIANCUT)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
    out.parent.mkdir(parents=True, exist_ok=True)
    q[0].save(
        out,
        save_all=True,
        append_images=q[1:],
        duration=round(1000 / fps),
        loop=0,
        optimize=True,
        disposal=1,
    )
    return out.stat().st_size


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("frames", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--fps", type=int, default=20)
    p.add_argument("--width", type=int)
    p.add_argument("--colours", type=int, default=128)
    a = p.parse_args()
    files = sorted(a.frames.glob("frame-*.png"))
    size = make_gif(files, a.out, a.fps, a.width, a.colours)
    print(f"{a.out}: {len(files)} frames, {size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
