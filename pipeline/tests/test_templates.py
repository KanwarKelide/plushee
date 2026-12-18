import json
from pathlib import Path

import pytest

from live_mascot_pipeline import templates as T

REPO = Path(__file__).resolve().parents[2]


def test_shipped_catalogue_is_valid():
    # The catalogue is batch input, so it may list subjects that never shipped (e.g. a failed
    # run kept for a re-run). Names must be unique and every shipped template must be in it.
    cat = T.load_catalogue(REPO / "templates" / "catalogue.json")
    names = [t.name for t in cat.templates]
    assert len(names) == len(set(names))
    index = json.loads((REPO / "templates" / "index.json").read_text(encoding="utf-8"))
    assert {t["name"] for t in index["templates"]} <= set(names)
    category = {t.name: t.category for t in cat.templates}
    assert all(t["category"] == category[t["name"]] for t in index["templates"])


def test_pick_finalises_and_writes_index(tmp_path, monkeypatch):
    run = tmp_path / "run" / "glb"
    run.mkdir(parents=True)
    (run / "blob_2.glb").write_bytes(b"glTF-placeholder")
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "catalogue.json").write_text((REPO / "templates" / "catalogue.json").read_text())

    def fake_finalize(src: Path, dest: Path) -> str:
        dest.write_bytes(src.read_bytes())
        return "ok"

    monkeypatch.setattr(T, "finalize", fake_finalize)
    T.pick(run, "blob", 2, tdir)
    assert (tdir / "blob.glb").read_bytes() == b"glTF-placeholder"
    idx = json.loads((tdir / "index.json").read_text())
    entry = idx["templates"][0]
    assert entry["name"] == "blob" and entry["file"] == "blob.glb"
    assert entry["category"] == "characters"
    assert entry["palette"] == {"a": "#ff9466", "b": "#ffe6cf"}
    assert entry["bytes"] == len(b"glTF-placeholder")
    assert entry["source"] == {"seed": 2}


def test_pick_unknown_name_fails(tmp_path):
    with pytest.raises(KeyError):
        T.pick(tmp_path, "unicorn", 1, REPO / "templates")


def test_check_templates_finds_mismatches(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps({"version": 1, "templates": [
        {"name": "blob", "category": "characters", "file": "blob.glb", "description": "d",
         "tags": ["t"], "palette": {"a": "#ff9466", "b": "#ffe6cf"}, "bytes": 4,
         "source": {"seed": 1}}]}))
    (tmp_path / "blob.glb").write_bytes(b"1234")
    (tmp_path / "extra.glb").write_bytes(b"1234")
    errors = T.check_templates(tmp_path, minimum=2)
    assert any("extra.glb" in e for e in errors)
    assert any("at least 2" in e for e in errors)
