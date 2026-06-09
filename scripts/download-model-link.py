#!/usr/bin/env python3
"""Download or locate a printable 3D model source file.

Supported inputs:
- Local .zip/.stl/.3mf/.obj files
- Direct downloadable .zip/.stl/.3mf/.obj URLs
- Thingiverse thing URLs/IDs via the public ZIP endpoint when available

This public helper intentionally does not automate browser sessions, bypass login
flows, call private APIs, or print downloaded G-code.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.parse
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import requests

from exceptions import DownloadError, SafetyError, ValidationError

SUPPORTED_SUFFIXES = {".zip", ".stl", ".3mf", ".obj"}
REJECTED_SUFFIXES = {".gcode", ".gc", ".bgcode", ".exe", ".dmg", ".pkg", ".app", ".sh", ".py", ".js"}
DEFAULT_JOB_ROOT = Path("/tmp/elegoo-centauri-print")
DEFAULT_MAX_DOWNLOAD_BYTES = 500 * 1024 * 1024
UA = "Mozilla/5.0 (compatible; ElegooCentauriPrintHelper/1.0)"


@dataclass
class DownloadResult:
    source: str
    platform: str
    downloaded_path: str
    job_dir: str
    method: str
    sha256: str
    size: int
    notes: list[str]


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def slugify(value: str, default: str = "model") -> str:
    value = urllib.parse.unquote(value)
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return value[:80] or default


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def make_job_dir(source: str, root: Path) -> Path:
    parsed = urllib.parse.urlparse(source)
    stem = slugify(Path(parsed.path).name or parsed.netloc or Path(source).name or "model")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    digest = hashlib.sha1(source.encode("utf-8")).hexdigest()[:8]
    job_dir = root / f"{stamp}-{stem}-{digest}"
    job_dir.mkdir(parents=True, exist_ok=False)
    return job_dir


def validate_source_file(path: Path, max_size: int = DEFAULT_MAX_DOWNLOAD_BYTES) -> None:
    if not path.is_file():
        raise ValidationError(f"Not a file: {path}")
    if path.stat().st_size < 100:
        raise ValidationError(f"File is suspiciously small: {path} ({path.stat().st_size} bytes)")
    if path.stat().st_size > max_size:
        raise ValidationError(f"File exceeds size limit: {path} ({path.stat().st_size} > {max_size} bytes)")
    suffix = path.suffix.lower()
    if suffix in REJECTED_SUFFIXES:
        raise SafetyError(f"Refusing rejected file type {suffix}: {path}")
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValidationError(f"Unsupported file type {suffix or '(none)'}: {path}")
    if suffix == ".zip" and not zipfile.is_zipfile(path):
        raise ValidationError(f"File has .zip suffix but is not a valid ZIP: {path}")


def copy_local_file(source: Path, job_dir: Path, notes: list[str], max_size: int) -> Path:
    source = source.expanduser().resolve()
    validate_source_file(source, max_size=max_size)
    dest = job_dir / slugify(source.name, "model" + source.suffix.lower())
    shutil.copy2(source, dest)
    notes.append(f"copied local file {source}")
    return dest


def safe_filename_from_response(resp: requests.Response, fallback: str) -> str:
    cd = resp.headers.get("Content-Disposition", "")
    for pat in [r"filename\*=UTF-8''([^;]+)", r'filename="?([^";]+)"?']:
        m = re.search(pat, cd, re.I)
        if m:
            return slugify(Path(urllib.parse.unquote(m.group(1))).name, fallback)
    path_name = Path(urllib.parse.urlparse(resp.url).path).name
    return slugify(path_name or fallback, fallback)


def download_url(url: str, job_dir: Path, fallback_name: str, notes: list[str], max_size: int) -> Path:
    eprint(f"Downloading: {url}")
    resp = requests.get(url, headers={"User-Agent": UA, "Accept": "*/*"}, timeout=90, stream=True, allow_redirects=True)
    resp.raise_for_status()
    name = safe_filename_from_response(resp, fallback_name)
    if not Path(name).suffix:
        ctype = resp.headers.get("Content-Type", "").lower()
        if "zip" in ctype or "octet-stream" in ctype:
            name += ".zip"
    dest = job_dir / name
    total = 0
    with dest.open("wb") as f:
        for chunk in resp.iter_content(1024 * 1024):
            if chunk:
                total += len(chunk)
                if total > max_size:
                    raise DownloadError(f"Download exceeds size limit ({max_size} bytes): {url}")
                f.write(chunk)
    validate_source_file(dest, max_size=max_size)
    notes.append(f"downloaded {url}")
    return dest


def platform_for(source: str) -> str:
    host = urllib.parse.urlparse(source).netloc.lower()
    if "thingiverse.com" in host:
        return "thingiverse"
    if "printables.com" in host:
        return "printables"
    if "makerworld.com" in host:
        return "makerworld"
    if host:
        return "direct-url"
    return "local"


def thingiverse_zip_url(source: str) -> str | None:
    m = re.search(r"thing:(\d+)", source) or re.search(r"/thing/(\d+)", source) or re.search(r"thingiverse\.com/.*?(\d+)", source)
    if not m:
        return None
    return f"https://tv-zip.thingiverse.com/zip/{m.group(1)}"


def resolve(source: str, job_root: Path, max_size: int = DEFAULT_MAX_DOWNLOAD_BYTES) -> DownloadResult:
    job_dir = make_job_dir(source, job_root)
    notes: list[str] = []
    src_path = Path(source).expanduser()
    platform = platform_for(source)

    if src_path.exists():
        downloaded = copy_local_file(src_path, job_dir, notes, max_size=max_size)
        method = "local-copy"
    else:
        parsed = urllib.parse.urlparse(source)
        if parsed.scheme not in {"http", "https"}:
            raise DownloadError(f"Input is neither an existing file nor an HTTP(S) URL: {source}")

        suffix = Path(parsed.path).suffix.lower()
        if suffix in SUPPORTED_SUFFIXES:
            downloaded = download_url(source, job_dir, Path(parsed.path).name or "model" + suffix, notes, max_size=max_size)
            method = "direct-url"
        elif platform == "thingiverse" and (zip_url := thingiverse_zip_url(source)):
            downloaded = download_url(zip_url, job_dir, "thingiverse-model.zip", notes, max_size=max_size)
            method = "thingiverse-zip"
        else:
            raise DownloadError(
                "This public downloader only supports local files, direct downloadable "
                ".zip/.stl/.3mf/.obj URLs, and simple Thingiverse thing links. "
                "Download the model archive manually and pass the local path."
            )

    return DownloadResult(
        source=source,
        platform=platform,
        downloaded_path=str(downloaded),
        job_dir=str(job_dir),
        method=method,
        sha256=file_sha256(downloaded),
        size=downloaded.stat().st_size,
        notes=notes,
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Download or locate a 3D model source file for Elegoo Centauri printing.")
    p.add_argument("source", help="Local file, direct model URL, or supported model-page URL")
    p.add_argument("--job-root", default=str(DEFAULT_JOB_ROOT), help="Directory for per-print job folders")
    p.add_argument("--max-download-mb", type=int, default=500, help="Maximum local/downloaded source file size in MB")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    result = resolve(args.source, Path(args.job_root).expanduser(), max_size=args.max_download_mb * 1024 * 1024)
    meta_path = Path(result.job_dir) / "download-result.json"
    meta_path.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
    print(json.dumps(asdict(result), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
