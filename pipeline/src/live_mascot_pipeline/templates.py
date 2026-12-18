"""Template catalogue (batch input), index.json (shipped output), pick and the CI check."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .contract import MAX_GLB_BYTES, Palette
from .finalize import finalize
from .prep import Matte

NAME = r"^[a-z0-9-]+$"
Category = Literal["festivals", "animals", "objects", "food", "people", "characters"]


class CatalogueEntry(BaseModel):
    name: str = Field(pattern=NAME)
    category: Category
    subject: str
    prompt_colours: tuple[str, str]
    palette: Palette
    accessories: bool = False  # wears something: keep it, and paint it all the way round
    matte: Matte = "flood"  # "backdrop" for white, pale blue or navy paint (see backdrop.py)
    tags: list[str] = Field(min_length=1)
    description: str


class Catalogue(BaseModel):
    version: int = 1
    seeds: list[int] = Field(min_length=1)
    templates: list[CatalogueEntry]


class IndexEntry(BaseModel):
    name: str = Field(pattern=NAME)
    category: Category
    file: str
    description: str
    tags: list[str] = Field(min_length=1)
    palette: Palette
    bytes: int = Field(gt=0, le=MAX_GLB_BYTES)
    source: dict


class TemplateIndex(BaseModel):
    version: int = 1
    templates: list[IndexEntry] = []


def load_catalogue(path: Path) -> Catalogue:
    return Catalogue.model_validate_json(path.read_text(encoding="utf-8"))


def _load_index(path: Path) -> TemplateIndex:
    if not path.exists():
        return TemplateIndex()
    return TemplateIndex.model_validate_json(path.read_text(encoding="utf-8"))


def pick(glb_dir: Path, name: str, seed: int, templates_dir: Path) -> Path:
    """Finalise glb_dir/<name>_<seed>.glb into templates_dir/<name>.glb and index it."""
    cat = {t.name: t for t in load_catalogue(templates_dir / "catalogue.json").templates}
    entry = cat[name]  # KeyError for a name not in the catalogue
    dest = templates_dir / f"{name}.glb"
    finalize(glb_dir / f"{name}_{seed}.glb", dest)
    index = _load_index(templates_dir / "index.json")
    others = [t for t in index.templates if t.name != name]
    others.append(IndexEntry(
        name=name, category=entry.category, file=dest.name, description=entry.description,
        tags=entry.tags, palette=entry.palette, bytes=dest.stat().st_size, source={"seed": seed},
    ))
    index.templates = sorted(others, key=lambda t: t.name)
    (templates_dir / "index.json").write_text(index.model_dump_json(indent=2) + "\n",
                                              encoding="utf-8")
    return dest


def check_templates(templates_dir: Path, minimum: int = 12) -> list[str]:
    errors: list[str] = []
    try:
        index = _load_index(templates_dir / "index.json")
    except ValueError as e:
        return [f"index.json invalid: {e}"]
    listed = {t.file for t in index.templates}
    on_disk = {p.name for p in templates_dir.glob("*.glb")}
    for f in sorted(on_disk - listed):
        errors.append(f"{f} is not listed in index.json")
    for f in sorted(listed - on_disk):
        errors.append(f"index.json lists {f}, which does not exist")
    for t in index.templates:
        p = templates_dir / t.file
        if t.file != f"{t.name}.glb":
            errors.append(f"{t.name}: file must be {t.name}.glb")
        if p.exists() and p.stat().st_size != t.bytes:
            errors.append(f"{t.file}: index says {t.bytes} bytes, file has {p.stat().st_size}")
    if len(index.templates) < minimum:
        errors.append(f"need at least {minimum} templates, found {len(index.templates)}")
    return errors
