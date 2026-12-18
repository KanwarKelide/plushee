"""Command line for local, CPU-only pipeline tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

from . import licenses
from . import templates as tpl
from .anchors import AXES, UP, anchors_from_uv
from .assemble import assemble
from .contract import Palette
from .finalize import REPO
from .prep import prep2d
from .preview import contact_sheet


def _anchor_check(args: argparse.Namespace) -> int:
    loaded = trimesh.load(args.glb, force="mesh")
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    pts = [(e["u"], e["v"]) for e in meta["eyes"]]
    hits = anchors_from_uv(loaded, pts, front=args.front)
    size = float(np.ptp(loaded.vertices, axis=0).max())
    right = np.cross(UP, AXES[args.front])
    width = float(np.ptp(loaded.vertices @ right))  # eye radius is normalised to this
    scene = trimesh.Scene()
    scene.add_geometry(loaded, node_name="body")
    for i, ((pos, normal), eye) in enumerate(zip(hits, meta["eyes"], strict=True)):
        r = max(eye["radius"] * width, 0.01 * size)
        marker = trimesh.creation.icosphere(subdivisions=2, radius=r)
        marker.apply_translation(pos + normal * r * 0.3)
        marker.visual.vertex_colors = [20, 20, 20, 255]
        scene.add_geometry(marker, node_name=f"eye_{i}")
    scene.export(args.out)
    print(f"wrote {args.out}")
    return 0


def _assemble(args: argparse.Namespace) -> int:
    rgb = np.asarray(Image.open(args.image).convert("RGB"))
    raw = trimesh.load(args.mesh, force="mesh")
    palette = Palette(a=args.palette[0], b=args.palette[1]) if args.palette else None
    prep = prep2d(rgb, matte=args.matte)
    out = assemble(prep, raw, name=args.name, palette=palette, front=args.front)
    dest = Path(args.out)
    dest.write_bytes(out.glb)
    dest.with_suffix(".json").write_text(json.dumps(out.report, indent=2), encoding="utf-8")
    print(json.dumps(out.report))
    return 0


def _preview(args: argparse.Namespace) -> int:
    paths = sorted(Path(args.dir).glob("*.glb"))
    if not paths:
        print(f"no .glb files in {args.dir}", file=sys.stderr)
        return 1
    contact_sheet(paths, size=args.size).save(args.out)
    print(f"wrote {args.out} ({len(paths)} mascots)")
    return 0


def _pick(args: argparse.Namespace) -> int:
    dest = tpl.pick(Path(args.glb_dir), args.name, args.seed, Path(args.templates))
    print(f"picked {args.name} seed {args.seed} -> {dest}")
    return 0


def _check_templates(args: argparse.Namespace) -> int:
    errors = tpl.check_templates(Path(args.templates), minimum=args.minimum)
    for e in errors:
        print(f"FAIL {e}", file=sys.stderr)
    if not errors:
        print("templates ok")
    return 1 if errors else 0


def _check_licenses(args: argparse.Namespace) -> int:
    # The spike notebook is the frozen record of the gate run (it installed pymeshlab for
    # TripoSG's simplify_mesh); only the batch and check notebooks are scanned.
    problems = licenses.check_python()
    for nb in ("batch", "check"):
        problems += licenses.scan_notebooks(REPO / "notebooks/kaggle" / nb)
    if not args.skip_npm:
        problems += licenses.check_npm(REPO)
    for p in problems:
        print(f"FAIL {p}", file=sys.stderr)
    if not problems:
        print("licences ok")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="live-mascot-pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("anchor-check", help="place eye markers on a mesh for visual scoring")
    a.add_argument("glb")
    a.add_argument("meta", help="JSON with eyes[{u,v,radius}] from the prep stage")
    a.add_argument("--front", choices=sorted(AXES), default="+z")
    a.add_argument("--out", required=True)
    a.set_defaults(fn=_anchor_check)
    s = sub.add_parser("assemble", help="reference image + raw mesh -> contract GLB")
    s.add_argument("image", help="the reference PNG that was fed to image-to-3D")
    s.add_argument("mesh", help="raw mesh from image-to-3D")
    s.add_argument("--name", required=True)
    s.add_argument("--palette", nargs=2, metavar=("A", "B"), help="#rrggbb #rrggbb")
    s.add_argument("--front", choices=sorted(AXES), default="+z")
    s.add_argument("--matte", choices=("flood", "backdrop"), default="flood")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=_assemble)
    v = sub.add_parser("preview", help="contact sheet of every GLB in a folder")
    v.add_argument("dir")
    v.add_argument("--out", required=True)
    v.add_argument("--size", type=int, default=200)
    v.set_defaults(fn=_preview)
    k = sub.add_parser("pick", help="finalise one seed into templates/ and index it")
    k.add_argument("glb_dir")
    k.add_argument("name")
    k.add_argument("seed", type=int)
    k.add_argument("--templates", default="templates")
    k.set_defaults(fn=_pick)
    c = sub.add_parser("check-templates", help="index.json and files agree (CI gate)")
    c.add_argument("templates", nargs="?", default="templates")
    c.add_argument("--minimum", type=int, default=12)
    c.set_defaults(fn=_check_templates)
    lc = sub.add_parser("check-licenses", help="fail on a non-allowlisted licence (CI gate)")
    lc.add_argument("--skip-npm", action="store_true")
    lc.set_defaults(fn=_check_licenses)
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
