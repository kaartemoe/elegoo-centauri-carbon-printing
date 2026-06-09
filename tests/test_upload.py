"""Tests for ws-print.py helpers."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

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


ws = load_script("ws-print.py")


class TestBuildMultipartBody:
    def test_contains_boundary(self) -> None:
        body = ws.build_multipart_body(
            {"Check": "1", "Offset": "0"},
            "File",
            "model.gcode",
            b"G1 X0\n",
            "----TestBoundary",
        )
        assert b"----TestBoundary" in body

    def test_contains_filename(self) -> None:
        body = ws.build_multipart_body(
            {}, "File", "test.gcode", b"data", "----B"
        )
        assert b'filename="test.gcode"' in body

    def test_contains_fields(self) -> None:
        body = ws.build_multipart_body(
            {"Check": "1", "Offset": "512"},
            "File",
            "model.gcode",
            b"data",
            "----B",
        )
        assert b'"Check"' in body
        assert b"512" in body

    def test_contains_file_data(self) -> None:
        data = b"G1 X100 Y200\n"
        body = ws.build_multipart_body({}, "File", "f.gcode", data, "----B")
        assert data in body


class TestFileMd5:
    def test_deterministic(self, tmp_path: Path) -> None:
        f = tmp_path / "test.bin"
        f.write_bytes(b"hello world")
        h1 = ws.file_md5(f)
        h2 = ws.file_md5(f)
        assert h1 == h2
        assert len(h1) == 32  # MD5 hex length

    def test_different_content_different_hash(self, tmp_path: Path) -> None:
        f1 = tmp_path / "a.bin"
        f1.write_bytes(b"content a")
        f2 = tmp_path / "b.bin"
        f2.write_bytes(b"content b")
        assert ws.file_md5(f1) != ws.file_md5(f2)


class TestResponseIndicatesFailure:
    def test_ack_1_is_failure(self) -> None:
        assert ws.response_indicates_failure('{"Ack":1}') is not None

    def test_status_error_is_failure(self) -> None:
        assert ws.response_indicates_failure('{"Status":"error"}') is not None

    def test_data_1_is_failure(self) -> None:
        assert ws.response_indicates_failure('{"Data":1}') is not None

    def test_ack_0_is_success(self) -> None:
        assert ws.response_indicates_failure('{"Ack":0}') is None

    def test_code_000000_is_success(self) -> None:
        assert ws.response_indicates_failure('{"code":"000000"}') is None

    def test_invalid_json_returns_none(self) -> None:
        assert ws.response_indicates_failure("not json") is None

    def test_empty_object_returns_none(self) -> None:
        assert ws.response_indicates_failure("{}") is None


class TestWsFraming:
    """Test WebSocket frame construction (send_ws_text)."""

    def test_small_message_frame(self) -> None:
        """Verify frame structure for messages < 126 bytes."""
        mock_sock = MagicMock()
        ws.send_ws_text(mock_sock, "hello")
        mock_sock.sendall.assert_called_once()
        frame = mock_sock.sendall.call_args[0][0]
        # First byte: 0x81 (FIN + text opcode)
        assert frame[0] == 0x81
        # Second byte: 0x80 | length (masked)
        assert frame[1] == (0x80 | 5)
