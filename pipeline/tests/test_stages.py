import importlib
import sys


def test_gpu_module_imports_without_torch():
    sys.modules.pop("torch", None)
    gpu = importlib.import_module("live_mascot_pipeline.gpu")
    assert "torch" not in sys.modules
    assert gpu.KLEIN_REPO == "black-forest-labs/FLUX.2-klein-4B"
    assert gpu.TRIPOSG_COMMIT == "fc5c40990181e2a756c4e0b1c2f4d6b5202faf8c"


def test_wrappers_match_stage_protocols():
    from live_mascot_pipeline.gpu import KleinTextToImage, TripoSGShape
    from live_mascot_pipeline.stages import ShapeFromImage, TextToImage

    assert callable(KleinTextToImage.__call__) and callable(TripoSGShape.__call__)
    assert {"__call__"} <= set(dir(TextToImage)) and {"__call__"} <= set(dir(ShapeFromImage))
