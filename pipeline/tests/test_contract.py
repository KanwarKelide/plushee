import pytest
from pydantic import ValidationError

from live_mascot_pipeline.contract import Anchor, EyeAnchor, MascotMeta, Palette, hex_colour


def _meta(**kw):
    base = dict(
        name="blob",
        palette=Palette(a="#ff9466", b="#ffe6cf"),
        height=1.87,
        eyes=(
            EyeAnchor(pos=(-0.2, 1.3, 0.6), normal=(0, 0, 1), radius=0.1),
            EyeAnchor(pos=(0.2, 1.3, 0.6), normal=(0, 0, 1), radius=0.1),
        ),
        mouth=Anchor(pos=(0, 1.2, 0.62), normal=(0, 0, 1)),
    )
    base.update(kw)
    return MascotMeta(**base)


def test_extras_shape_matches_runtime_contract():
    ex = _meta().extras()
    block = ex["plushee"]
    assert block["contract"] == 1
    assert block["pivot"] == [0.0, 0.0, 0.0]
    assert block["eyes"][0]["radius"] == 0.1
    assert block["mouth"]["pos"] == [0.0, 1.2, 0.62]
    assert "cheeks" not in block  # omitted, not null


def test_cheeks_written_when_present():
    c = Anchor(pos=(0.3, 1.2, 0.5), normal=(0.5, 0, 0.8))
    assert len(_meta(cheeks=(c, c)).extras()["plushee"]["cheeks"]) == 2


@pytest.mark.parametrize(
    "bad",
    [dict(name="Blob Cat"), dict(height=0), dict(palette={"a": "#FFF", "b": "#ffe6cf"})],
)
def test_invalid_rejected(bad):
    with pytest.raises(ValidationError):
        _meta(**bad)


def test_hex_colour():
    assert hex_colour([255, 148, 102]) == "#ff9466"


@pytest.mark.parametrize(
    "bad",
    [
        dict(mouth={"pos": (0, float("nan"), 0.6), "normal": (0, 0, 1)}),
        dict(pivot=(0, float("inf"), 0)),
        dict(height=float("inf")),
        dict(height=float("nan")),
    ],
)
def test_non_finite_meta_rejected(bad):
    with pytest.raises(ValidationError):
        _meta(**bad)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_anchor_rejected(value):
    with pytest.raises(ValidationError):
        Anchor(pos=(0, value, 0), normal=(0, 0, 1))
    with pytest.raises(ValidationError):
        Anchor(pos=(0, 0, 0), normal=(value, 0, 1))
    with pytest.raises(ValidationError):
        EyeAnchor(pos=(0, 0, 0), normal=(0, 0, 1), radius=abs(value))
