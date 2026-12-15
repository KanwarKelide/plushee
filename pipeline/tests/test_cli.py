import json

import trimesh

from live_mascot_pipeline.cli import main


def test_anchor_check_writes_marked_glb(tmp_path):
    mesh = trimesh.creation.uv_sphere(radius=1.0, count=[32, 32])
    glb = tmp_path / "m.glb"
    mesh.export(glb)
    meta = tmp_path / "m.json"
    meta.write_text(
        json.dumps(
            {
                "eyes": [
                    {"u": 0.35, "v": 0.4, "radius": 0.05},
                    {"u": 0.65, "v": 0.4, "radius": 0.05},
                ]
            }
        )
    )
    out = tmp_path / "m.marked.glb"
    code = main(["anchor-check", str(glb), str(meta), "--front", "+z", "--out", str(out)])
    assert code == 0
    scene = trimesh.load(out)
    assert len(scene.geometry) == 3  # body + two eye markers


def test_marker_radius_scales_with_width_not_largest_extent(tmp_path):
    mesh = trimesh.creation.uv_sphere(radius=1.0, count=[32, 32])
    mesh.apply_scale([1.0, 4.0, 1.0])  # tall: width 2, height 8
    glb = tmp_path / "t.glb"
    mesh.export(glb)
    meta = tmp_path / "t.json"
    meta.write_text(json.dumps({"eyes": [{"u": 0.5, "v": 0.5, "radius": 0.05}]}))
    out = tmp_path / "t.marked.glb"
    assert main(["anchor-check", str(glb), str(meta), "--out", str(out)]) == 0
    scene = trimesh.load(out)
    marker = min(scene.geometry.values(), key=lambda g: g.extents.max())
    # radius = 0.05 * width(2) = 0.1, so diameter ~0.2 (not 0.05 * 8 * 2 = 0.8)
    assert abs(marker.extents.max() - 0.2) < 0.03
