import importlib.util
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_gif.py"


def _mod():
    spec = importlib.util.spec_from_file_location("make_gif", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_make_gif_writes_a_looping_animation(tmp_path):
    frames = []
    for i in range(6):
        p = tmp_path / f"frame-{i:04d}.png"
        Image.new("RGB", (40, 30), (40 * i, 120, 200 - 30 * i)).save(p)
        frames.append(p)
    out = tmp_path / "a.gif"
    size = _mod().make_gif(frames, out, fps=10)
    g = Image.open(out)
    assert size == out.stat().st_size
    assert g.n_frames == 6
    assert g.info["loop"] == 0
    assert g.info["duration"] == 100


def test_make_gif_refuses_no_frames(tmp_path):
    with pytest.raises(ValueError):
        _mod().make_gif([], tmp_path / "a.gif", fps=10)
