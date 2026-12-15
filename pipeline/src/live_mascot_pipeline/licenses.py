"""Licence allowlist gate (ADR 0001 §7)."""

from __future__ import annotations

import importlib.metadata as md
import json
import re
import shutil
import subprocess
from pathlib import Path

ALLOW = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSD", "ISC", "0BSD", "PSF-2.0",
         "MPL-2.0", "Unlicense", "HPND", "MIT-CMU",
         # numpy 2.x bundles Zlib and CC0 parts; both permissive (checked 2026-12-12)
         "Zlib", "CC0-1.0"}
ALIASES = {
    "Apache 2.0": "Apache-2.0", "Apache License 2.0": "Apache-2.0",
    "Apache Software License": "Apache-2.0", "Apache License, Version 2.0": "Apache-2.0",
    "MIT License": "MIT", "BSD License": "BSD", "3-Clause BSD License": "BSD-3-Clause",
    "Python Software Foundation License": "PSF-2.0",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}
BANNED = ("nvdiffrast", "pymeshlab", "diso")


def classify(expr: str) -> bool:
    expr = expr.strip()
    if not expr:
        return False
    if expr in ALIASES:
        expr = ALIASES[expr]
    if " OR " in expr:
        return any(classify(p) for p in expr.strip("()").split(" OR "))
    parts = [p.strip("() ") for p in re.split(r"\s+(?:AND|WITH)\s+", expr)]
    return all(ALIASES.get(p, p) in ALLOW for p in parts if p)


def _python_licence(dist: md.Distribution) -> str:
    meta = dist.metadata
    expr = meta.get("License-Expression") or ""
    if expr:
        return expr
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or []
                   if c.startswith("License :: OSI Approved")]
    if classifiers:
        return " OR ".join(classifiers)
    lic = (meta.get("License") or "").strip()
    return lic if len(lic) < 60 else ""  # a whole licence text pasted in: unknown


def check_python() -> list[str]:
    bad = []
    for d in md.distributions():
        name = d.metadata["Name"]
        lic = _python_licence(d)
        if name.lower() in BANNED or not classify(lic):
            bad.append(f"python {name}: {lic or 'unknown licence'}")
    return sorted(set(bad))


def check_npm(repo: Path) -> list[str]:
    pnpm = shutil.which("pnpm")
    if not pnpm:
        return ["pnpm not found"]
    res = subprocess.run([pnpm, "--filter", "plushee", "licenses", "list", "--prod", "--json"],
                         cwd=repo, capture_output=True, text=True)
    if res.returncode != 0:
        return [f"pnpm licenses failed: {res.stderr.strip()}"]
    data = json.loads(res.stdout or "{}")
    return [f"npm {p['name']}: {lic}" for lic, pkgs in data.items() if not classify(lic)
            for p in pkgs]


def scan_notebooks(root: Path) -> list[str]:
    out = []
    for f in sorted(root.rglob("*.py")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if "pip install" not in line:
                continue
            for b in BANNED:
                if b in line:
                    out.append(f"{f}: installs {b}")
    return out
