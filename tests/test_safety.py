from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    path = ROOT / "scripts" / name
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pfl = load_script("print-from-link.py")
dml = load_script("download-model-link.py")
ws = load_script("ws-print.py")


def write_zip(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)


def test_safe_name_sanitizes_printer_filename() -> None:
    assert pfl.safe_name("bad/name with spaces.gcode") == "bad-name-with-spaces.gcode"
    assert pfl.safe_name("***", "model.gcode") == "model.gcode"


def test_select_model_refuses_gcode(tmp_path: Path) -> None:
    gcode = tmp_path / "bad.gcode"
    gcode.write_text("G1 X0\n")
    with pytest.raises(RuntimeError, match="Refusing"):
        pfl.select_model(gcode, tmp_path)


def test_safe_extract_rejects_path_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "bad.zip"
    write_zip(archive, {"../escape.stl": b"solid x" * 50})
    with pytest.raises(RuntimeError, match="Unsafe ZIP path"):
        pfl.safe_extract_zip(archive, tmp_path / "out")


def test_safe_extract_rejects_scripts(tmp_path: Path) -> None:
    archive = tmp_path / "bad.zip"
    write_zip(archive, {"run.sh": b"#!/bin/sh\n"})
    with pytest.raises(RuntimeError, match="Refusing archive"):
        pfl.safe_extract_zip(archive, tmp_path / "out")


def test_select_model_single_candidate(tmp_path: Path) -> None:
    archive = tmp_path / "one.zip"
    write_zip(archive, {"model.stl": b"solid model\n" * 20})
    selected = pfl.select_model(archive, tmp_path)
    assert selected.name == "model.stl"


def test_select_model_requires_preferred_for_multiple_candidates(tmp_path: Path) -> None:
    archive = tmp_path / "many.zip"
    write_zip(archive, {"a.stl": b"solid a\n" * 20, "b.stl": b"solid b\n" * 20})
    with pytest.raises(RuntimeError, match="multiple printable files"):
        pfl.select_model(archive, tmp_path)
    selected = pfl.select_model(archive, tmp_path / "preferred", preferred="b")
    assert selected.name == "b.stl"


def test_zip_limits(tmp_path: Path) -> None:
    archive = tmp_path / "too-many.zip"
    write_zip(archive, {"a.stl": b"solid a\n" * 20, "b.stl": b"solid b\n" * 20})
    with pytest.raises(RuntimeError, match="too many files"):
        pfl.safe_extract_zip(archive, tmp_path / "out", max_files=1)
    with pytest.raises(RuntimeError, match="uncompressed size"):
        pfl.safe_extract_zip(archive, tmp_path / "out2", max_extracted_bytes=10)


def test_download_validate_rejects_size_and_suffix(tmp_path: Path) -> None:
    stl = tmp_path / "model.stl"
    stl.write_bytes(b"x" * 200)
    dml.validate_source_file(stl, max_size=500)
    with pytest.raises(RuntimeError, match="size limit"):
        dml.validate_source_file(stl, max_size=100)
    bad = tmp_path / "bad.gcode"
    bad.write_bytes(b"x" * 200)
    with pytest.raises(RuntimeError, match="rejected"):
        dml.validate_source_file(bad)


def test_response_failure_detection() -> None:
    assert ws.response_indicates_failure('{"Ack":1}') is not None
    assert ws.response_indicates_failure('{"Status":"error"}') is not None
    assert ws.response_indicates_failure('{"Ack":0}') is None
    assert ws.response_indicates_failure('not json') is None
