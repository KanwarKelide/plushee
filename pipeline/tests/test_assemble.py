import json

import numpy as np
import trimesh
from PIL import Image

from live_mascot_pipeline.assemble import assemble, match_regions
from live_mascot_pipeline.cli import main
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.glb import read_glb_json
from live_mascot_pipeline.prep import prep2d


def _raw_mesh() -> trimesh.Trimesh:
    return trimesh.creation.icosphere(subdivisions=5, radius=1.0)  # 20480 faces, centred


def test_assemble_writes_a_contract_glb(grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), _raw_mesh(), name="blob",
                   palette=Palette(a="#ff9466", b="#ffe6cf"))
    g = read_glb_json(out.glb)
    block = g["nodes"][0]["extras"]["plushee"]
    assert block["name"] == "blob" and block["palette"] == {"a": "#ff9466", "b": "#ffe6cf"}
    assert abs(block["height"] - 2.0) < 0.05
    assert block["pivot"] == [0.0, 0.0, 0.0]
    assert all(e["pos"][2] > 0.5 for e in block["eyes"])
    assert 0.02 < out.report["region_b_share"] < 0.5  # the belly, front only
    assert out.report["faces"] <= 20_000
    assert len(out.glb) < 1_000_000


def test_measured_palette_used_when_none_given(grey_mascot_rgb):
    out = assemble(prep2d(grey_mascot_rgb), _raw_mesh(), name="blob")
    pal = out.meta.palette
    assert pal.a.startswith("#") and pal.a != pal.b


def test_cli_assemble(tmp_path, grey_mascot_rgb):
    img, mesh, glb = tmp_path / "ref.png", tmp_path / "raw.glb", tmp_path / "out.glb"
    Image.fromarray(grey_mascot_rgb).save(img)
    _raw_mesh().export(mesh)
    rc = main(["assemble", str(img), str(mesh), "--name", "blob", "--palette", "#ff9466",
               "#ffe6cf", "--out", str(glb)])
    assert rc == 0
    assert read_glb_json(glb.read_bytes())["nodes"][0]["name"] == "body"
    assert json.loads((tmp_path / "out.json").read_text())["faces"] <= 20_000


def test_match_regions_keeps_order_when_designed_matches():
    measured = np.array([[226, 140, 100], [226, 210, 190]], np.uint8)  # shaded orange, cream
    assert match_regions(measured, Palette(a="#ff9466", b="#ffe6cf")) is False


def test_match_regions_swaps_when_larger_cluster_is_secondary():
    # A penguin whose cream belly is the larger cluster: designed a = navy body, b = white belly.
    measured = np.array([[214, 208, 196], [38, 46, 84]], np.uint8)  # shaded cream, shaded navy
    assert match_regions(measured, Palette(a="#1f2a55", b="#ffffff")) is True


def test_assemble_flips_regions_to_match_designed_palette(grey_mascot_rgb):
    # The orange body is the larger measured cluster (label 0); designing it as b must flip.
    prep = prep2d(grey_mascot_rgb)
    kept = assemble(prep, _raw_mesh(), name="blob", palette=Palette(a="#ff9466", b="#ffe6cf"))
    flipped = assemble(prep, _raw_mesh(), name="blob", palette=Palette(a="#ffe6cf", b="#ff9466"))
    # Front: belly and body trade labels. Back and hidden faces stay a (the designed body colour)
    # either way, so the flipped share is the orange front only, well under half the mesh.
    assert kept.report["region_b_share"] < 0.5
    assert flipped.report["region_b_share"] < 0.5
    assert flipped.report["region_b_share"] > kept.report["region_b_share"]
