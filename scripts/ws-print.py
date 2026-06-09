#!/usr/bin/env python3
"""Upload a G-code file to an Elegoo Centauri Carbon-class printer and start the print.

Flow:
1) HTTP multipart upload to /uploadFile/upload
2) One SDCP start-print message over ws://<ip>:3030/websocket

Printer IP and mainboard ID must be passed with flags or environment variables.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import os
import socket
import struct
import sys
import time
import uuid
from pathlib import Path

DEFAULT_PORT = 3030
CHUNK_SIZE = 1024 * 1024


def build_multipart_body(fields: dict[str, str], file_field: str, filename: str, chunk: bytes, boundary: str) -> bytes:
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode("utf-8"))
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode("utf-8"))
    parts.append(chunk)
    parts.append(b"\r\n")
    parts.append((f"--{boundary}--\r\n").encode("utf-8"))
    return b"".join(parts)


def file_md5(path: Path) -> str:
    """MD5 hash required by the printer upload protocol (S-File-MD5 field)."""
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def file_sha256(path: Path) -> str:
    """SHA-256 hash for integrity verification (logged, not sent to printer)."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def upload_file(host: str, http_port: int, local_path: Path, printer_filename: str) -> str:
    file_hash = file_md5(local_path)
    transfer_uuid = uuid.uuid4().hex
    boundary = "----ElegooCentauri" + uuid.uuid4().hex
    total_size = local_path.stat().st_size

    conn = http.client.HTTPConnection(host, http_port, timeout=60)
    try:
        offset = 0
        with local_path.open("rb") as f:
            while offset < total_size:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                fields = {
                    "Check": "1",
                    "S-File-MD5": file_hash,
                    "Offset": str(offset),
                    "Uuid": transfer_uuid,
                    "TotalSize": str(total_size),
                }
                body = build_multipart_body(fields, "File", printer_filename, chunk, boundary)
                headers = {
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                    "Content-Length": str(len(body)),
                    "Connection": "keep-alive",
                }
                conn.request("POST", "/uploadFile/upload", body=body, headers=headers)
                response = conn.getresponse()
                response_body = response.read().decode("utf-8", errors="replace")

                if response.status < 200 or response.status >= 300:
                    raise RuntimeError(f"Upload chunk failed: HTTP {response.status} {response.reason}: {response_body}")

                try:
                    payload = json.loads(response_body)
                except json.JSONDecodeError as exc:
                    raise RuntimeError(f"Upload chunk returned invalid JSON: {response_body}") from exc

                if payload.get("code") != "000000" or payload.get("success") is not True:
                    raise RuntimeError(f"Upload chunk rejected: {payload}")

                offset += len(chunk)
                if offset < total_size:
                    time.sleep(0.001)
        return transfer_uuid
    finally:
        conn.close()


def ws_handshake(sock: socket.socket, host: str, port: int) -> None:
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    request = (
        f"GET /websocket HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    ).encode("utf-8")
    sock.sendall(request)

    sock.settimeout(10)
    response = b""
    while b"\r\n\r\n" not in response:
        chunk = sock.recv(4096)
        if not chunk:
            break
        response += chunk
        if len(response) > 8192:
            break
    if b" 101 " not in response and b"101 Switching Protocols" not in response:
        raise RuntimeError(f"WebSocket handshake failed: {response[:500]!r}")


def send_ws_text(sock: socket.socket, message: str) -> None:
    payload = message.encode("utf-8")
    mask = os.urandom(4)
    masked = bytes(payload[i] ^ mask[i % 4] for i in range(len(payload)))
    frame = bytearray()
    frame.append(0x81)
    length = len(payload)
    if length < 126:
        frame.append(0x80 | length)
    elif length < (1 << 16):
        frame.append(0x80 | 126)
        frame.extend(struct.pack("!H", length))
    else:
        frame.append(0x80 | 127)
        frame.extend(struct.pack("!Q", length))
    frame.extend(mask)
    frame.extend(masked)
    sock.sendall(frame)


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            break
        data += chunk
    return data


def recv_ws_text(sock: socket.socket, timeout: float = 2.0) -> str | None:
    sock.settimeout(timeout)
    try:
        header = _recv_exact(sock, 2)
        if len(header) < 2:
            return None
        _, length_byte = header
        masked = bool(length_byte & 0x80)
        length = length_byte & 0x7F
        if length == 126:
            ext = _recv_exact(sock, 2)
            if len(ext) < 2:
                return None
            length = struct.unpack("!H", ext)[0]
        elif length == 127:
            ext = _recv_exact(sock, 8)
            if len(ext) < 8:
                return None
            length = struct.unpack("!Q", ext)[0]
        mask = _recv_exact(sock, 4) if masked else b""
        payload = _recv_exact(sock, length)
        if masked and mask:
            payload = bytes(payload[i] ^ mask[i % 4] for i in range(len(payload)))
        return payload.decode("utf-8", errors="replace")
    except socket.timeout:
        return None


def response_indicates_failure(reply: str) -> str | None:
    try:
        payload = json.loads(reply)
    except json.JSONDecodeError:
        return None
    text = json.dumps(payload, separators=(",", ":"))
    lower_text = text.lower()
    if '"ack":1' in lower_text or '"data":1' in lower_text or '"status":"error"' in lower_text:
        return text[:500]
    if '"code":"000000"' in text or '"Ack":0' in text or '"Data":0' in text:
        return None
    return None


def start_print(host: str, ws_port: int, mainboard: str, printer_filename: str, plate_type: int, calibration: bool) -> bool:
    request_id = uuid.uuid4().hex
    message = {
        "Id": mainboard,
        "Topic": f"sdcp/request/{mainboard}",
        "Data": {
            "Cmd": 128,
            "Data": {
                "Filename": printer_filename,
                "StartLayer": 0,
                "Calibration_switch": 1 if calibration else 0,
                "PrintPlatformType": plate_type,
                "Tlp_Switch": 0,
                "slot_map": [],
            },
            "RequestID": request_id,
            "MainboardID": mainboard,
            "TimeStamp": int(time.time() * 1000),
            "From": 1,
        },
    }

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(10)
    try:
        sock.connect((host, ws_port))
        ws_handshake(sock, host, ws_port)
        send_ws_text(sock, json.dumps(message, separators=(",", ":")))
        saw_reply = False
        for _ in range(3):
            reply = recv_ws_text(sock, timeout=1.5)
            if reply:
                saw_reply = True
                print(reply)
                failure = response_indicates_failure(reply)
                if failure:
                    raise RuntimeError(f"Printer rejected start command: {failure}")
            else:
                break
        return saw_reply
    finally:
        sock.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upload G-code to an Elegoo Centauri Carbon-class printer and start printing.")
    parser.add_argument("gcode_path", help="Local .gcode file to upload")
    parser.add_argument("printer_filename", nargs="?", help="Filename to show on the printer; defaults to local basename")
    parser.add_argument("--ip", default=os.environ.get("PRINTER_IP"), help="Printer IP; can also use PRINTER_IP")
    parser.add_argument("--mainboard", default=os.environ.get("PRINTER_MAINBOARD_ID"), help="Mainboard ID; can also use PRINTER_MAINBOARD_ID")
    parser.add_argument("--http-port", type=int, default=80, help="HTTP upload port; default 80")
    parser.add_argument("--ws-port", type=int, default=DEFAULT_PORT, help="WebSocket port; default 3030")
    parser.add_argument("--plate-type", type=int, choices=(0, 1), default=int(os.environ.get("PRINTER_PLATFORM_TYPE", "0")), help="0=textured/high-temp, 1=smooth/low-temp")
    parser.add_argument("--calibration", action="store_true", help="Set Calibration_switch=1; default is disabled")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.ip:
        print("Missing printer IP. Set PRINTER_IP or pass --ip.", file=sys.stderr)
        return 2
    if not args.mainboard:
        print("Missing mainboard ID. Set PRINTER_MAINBOARD_ID or pass --mainboard.", file=sys.stderr)
        return 2

    local_path = Path(args.gcode_path).expanduser().resolve()
    if not local_path.is_file():
        print(f"Missing local G-code file: {local_path}", file=sys.stderr)
        return 1

    printer_filename = args.printer_filename or local_path.name
    sha256 = file_sha256(local_path)
    print(f"Uploading {local_path} as {printer_filename}...")
    print(f"  SHA-256: {sha256}", file=sys.stderr)
    transfer_uuid = upload_file(args.ip, args.http_port, local_path, printer_filename)
    print(f"Upload complete (uuid={transfer_uuid}). Sending print command...")
    saw_reply = start_print(args.ip, args.ws_port, args.mainboard, printer_filename, args.plate_type, args.calibration)
    if saw_reply:
        print("Print command sent; received printer response above.")
    else:
        print("Print command sent; no response received before the WebSocket closed/timed out.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
