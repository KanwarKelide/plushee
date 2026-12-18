from live_mascot_pipeline.prompt import SPIKE_SUBJECTS, build_prompt


def test_prompt_frames_for_3d():
    p = build_prompt("round otter", "soft orange", "cream white").lower()
    for must in (
        "front view",
        "centered",
        "full body",
        "plain flat light grey background (#d9d9d9)",
        "no cast shadow",
        "no ground shadow",
        "flat cel-shaded colours",
    ):
        assert must in p
    for banned in ("lower-left", "lower left", "corner", "cropped", "logo", "icon"):
        assert banned not in p
    assert "round otter" in p and "soft orange" in p and "cream white" in p


def test_accessories_flag_only_drops_the_ban():
    plain = build_prompt("santa", "red", "white")
    dressed = build_prompt("santa", "red", "white", accessories=True)
    assert plain == dressed + ", no accessories"


def test_spike_subjects_cover_shapes():
    assert len(SPIKE_SUBJECTS) == 10
    assert any("ghost" in s for s in SPIKE_SUBJECTS)
    assert any("ears" in s for s in SPIKE_SUBJECTS)
