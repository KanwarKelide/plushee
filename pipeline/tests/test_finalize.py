import shutil

import pytest
import trimesh

from live_mascot_pipeline.assemble import assemble
from live_mascot_pipeline.contract import Palette
from live_mascot_pipeline.finalize import REPO, FinalizeError, finalize
from live_mascot_pipeline.glb import read_glb_json
from live_mascot_pipeline.prep import prep2d

needs_node = pytest.mark.skipif(
    shutil.which("node") is None
    or shutil.which("npx") is None
    or not (REPO / "packages/plushee/dist").is_dir(),
    reason="needs node, npx and a built plushee package (pnpm --filter plushee build)",
)


@needs_node
def test_finalize_keeps_contract_and_validates(tmp_path, grey_mascot_rgb):
    raw = trimesh.creation.icosphere(subdivisions=5)
    out = assemble(prep2d(grey_mascot_rgb), raw, name="blob",
                   palette=Palette(a="#ff9466", b="#ffe6cf"))
    src, dest = tmp_path / "in.glb", tmp_path / "out.glb"
    src.write_bytes(out.glb)
    finalize(src, dest)
    g = read_glb_json(dest.read_bytes())
    body = [n for n in g["nodes"] if n.get("name") == "body"]
    assert len(body) == 1 and body[0]["extras"]["plushee"]["name"] == "blob"


@needs_node
def test_finalize_rejects_a_broken_glb(tmp_path):
    src = tmp_path / "in.glb"
    trimesh.creation.box().export(src)  # no body node, no contract
    with pytest.raises(FinalizeError, match="FAIL"):
        finalize(src, tmp_path / "out.glb")
