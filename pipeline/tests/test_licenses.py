from live_mascot_pipeline.licenses import classify, scan_notebooks


def test_classify():
    assert classify("MIT") is True
    assert classify("Apache 2.0") is True
    assert classify("BSD-3-Clause AND 0BSD AND MIT") is True
    assert classify("GPL-3.0-or-later OR MIT") is True
    assert classify("GPL-3.0-only") is False
    assert classify("CC-BY-NC-4.0") is False
    assert classify("") is False


def test_scan_notebooks_flags_banned(tmp_path):
    nb = tmp_path / "nb.py"
    nb.write_text('sh("pip install nvdiffrast")\n')
    assert scan_notebooks(tmp_path) == [f"{nb}: installs nvdiffrast"]
    nb.write_text('sh("grep -vE \'^(numpy|pymeshlab)\\\\b\' req.txt")\n')  # excluding is fine
    assert scan_notebooks(tmp_path) == []


def test_scan_notebooks_flags_diso(tmp_path):
    nb = tmp_path / "nb.py"
    nb.write_text('sh("TORCH_CUDA_ARCH_LIST=7.5 pip install -q --no-build-isolation diso")\n')
    assert scan_notebooks(tmp_path) == [f"{nb}: installs diso"]
