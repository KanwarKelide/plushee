import numpy as np
import trimesh

from live_mascot_pipeline.assemble import assemble
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.prep import prep2d
from live_mascot_pipeline.preview import contact_sheet, render_views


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
