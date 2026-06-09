"""Tests for download-model-link.py helpers."""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    path = ROOT / "scripts" / name
    mod_name = name.replace("-", "_").replace(".py", "")
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


dml = load_script("download-model-link.py")


class TestSlugify:
    def test_basic(self) -> None:
        assert dml.slugify("hello world") == "hello-world"

    def test_strips_special_chars(self) -> None:
        assert dml.slugify("***model***") == "model"

    def test_url_decode(self) -> None:
        assert dml.slugify("model%20file.stl") == "model-file.stl"

    def test_truncates_long_names(self) -> None:
        result = dml.slugify("a" * 200)
        assert len(result) <= 80

    def test_default_for_empty(self) -> None:
        assert dml.slugify("***", "fallback") == "fallback"

    def test_strips_leading_trailing(self) -> None:
        assert dml.slugify("...name...") == "name"


class TestPlatformFor:
    def test_thingiverse(self) -> None:
        assert dml.platform_for("https://www.thingiverse.com/thing:12345") == "thingiverse"

    def test_printables(self) -> None:
        assert dml.platform_for("https://www.printables.com/model/12345") == "printables"

    def test_makerworld(self) -> None:
        assert dml.platform_for("https://makerworld.com/en/models/12345") == "makerworld"

    def test_direct_url(self) -> None:
        assert dml.platform_for("https://example.com/model.stl") == "direct-url"

    def test_local(self) -> None:
        assert dml.platform_for("/path/to/model.stl") == "local"


class TestThingiverseZipUrl:
    def test_thing_id_format(self) -> None:
        url = dml.thingiverse_zip_url("thing:12345")
        assert url == "https://tv-zip.thingiverse.com/zip/12345"

    def test_full_url(self) -> None:
        url = dml.thingiverse_zip_url("https://www.thingiverse.com/thing/67890")
        assert url == "https://tv-zip.thingiverse.com/zip/67890"

    def test_no_match(self) -> None:
        assert dml.thingiverse_zip_url("https://example.com/model.stl") is None


class TestValidateSourceFile:
    def test_rejects_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(RuntimeError, match="Not a file"):
            dml.validate_source_file(tmp_path / "missing.stl")

    def test_rejects_tiny_file(self, tmp_path: Path) -> None:
        tiny = tmp_path / "tiny.stl"
        tiny.write_bytes(b"x" * 10)
        with pytest.raises(RuntimeError, match="suspiciously small"):
            dml.validate_source_file(tiny)

    def test_rejects_oversized_file(self, tmp_path: Path) -> None:
        big = tmp_path / "big.stl"
        big.write_bytes(b"x" * 200)
        with pytest.raises(RuntimeError, match="size limit"):
            dml.validate_source_file(big, max_size=100)

    def test_rejects_gcode(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.gcode"
        bad.write_bytes(b"G1 X0\n" * 50)
        with pytest.raises(RuntimeError, match="rejected"):
            dml.validate_source_file(bad)

    def test_rejects_exe(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.exe"
        bad.write_bytes(b"MZ" + b"\x00" * 200)
        with pytest.raises(RuntimeError, match="rejected"):
            dml.validate_source_file(bad)

    def test_rejects_unsupported_suffix(self, tmp_path: Path) -> None:
        bad = tmp_path / "model.step"
        bad.write_bytes(b"x" * 200)
        with pytest.raises(RuntimeError, match="Unsupported"):
            dml.validate_source_file(bad)

    def test_rejects_fake_zip(self, tmp_path: Path) -> None:
        fake = tmp_path / "fake.zip"
        fake.write_bytes(b"not a zip" * 50)
        with pytest.raises(RuntimeError, match="not a valid ZIP"):
            dml.validate_source_file(fake)

    def test_accepts_valid_stl(self, tmp_path: Path) -> None:
        stl = tmp_path / "model.stl"
        stl.write_bytes(b"solid model\n" * 20)
        dml.validate_source_file(stl)  # Should not raise

    def test_accepts_valid_zip(self, tmp_path: Path) -> None:
        zp = tmp_path / "model.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr("model.stl", "solid model\n" * 20)
        dml.validate_source_file(zp)  # Should not raise


class TestFileSha256:
    def test_deterministic(self, tmp_path: Path) -> None:
        f = tmp_path / "test.bin"
        f.write_bytes(b"hello world")
        h1 = dml.file_sha256(f)
        h2 = dml.file_sha256(f)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex length


class TestMakeJobDir:
    def test_creates_directory(self, tmp_path: Path) -> None:
        job_dir = dml.make_job_dir("test-source", tmp_path)
        assert job_dir.is_dir()
        assert job_dir.parent == tmp_path

    def test_unique_directories(self, tmp_path: Path) -> None:
        d1 = dml.make_job_dir("source-a", tmp_path)
        d2 = dml.make_job_dir("source-b", tmp_path)
        assert d1 != d2
