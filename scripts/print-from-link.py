#!/usr/bin/env python3
"""Download/select/slice/upload/start a print for an Elegoo Centauri Carbon.

Accepts local model/archive files or URLs supported by download-model-link.py.
Refuses downloaded G-code and requires explicit selection when archives contain
multiple printable models.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DOWNLOADER = SCRIPT_DIR / "download-model-link.py"
SLICER_PY = SCRIPT_DIR / "slice-cli.py"
SLICER_SH = SCRIPT_DIR / "slice-cli.sh"
WS_PRINT = SCRIPT_DIR / "ws-print.py"
SUPPORTED_MODEL_SUFFIXES = {".stl", ".3mf", ".obj"}
REJECTED_SUFFIXES = {".gcode", ".gc", ".bgcode", ".exe", ".dmg", ".pkg", ".app", ".sh", ".py", ".js"}
DEFAULT_MAX_EXTRACTED_BYTES = 1024 * 1024 * 1024
DEFAULT_MAX_ZIP_FILES = 5000


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    eprint("+", " ".join(str(c) for c in cmd))
    return subprocess.run(cmd, text=True, **kwargs)


def safe_name(value: str, default: str = "model") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return value[:80] or default


def safe_extract_zip(zip_path: Path, dest: Path, max_extracted_bytes: int = DEFAULT_MAX_EXTRACTED_BYTES, max_files: int = DEFAULT_MAX_ZIP_FILES) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        dest_resolved = dest.resolve()
        infos = zf.infolist()
        if len(infos) > max_files:
            raise RuntimeError(f"ZIP contains too many files ({len(infos)} > {max_files})")
        total_uncompressed = 0
        for info in infos:
            name = info.filename
            target = (dest / name).resolve()
            if target != dest_resolved and not str(target).startswith(str(dest_resolved) + os.sep):
                raise RuntimeError(f"Unsafe ZIP path: {name}")
            suffix = Path(name).suffix.lower()
            if suffix in REJECTED_SUFFIXES:
                raise RuntimeError(f"Refusing archive containing {suffix}: {name}")
            total_uncompressed += info.file_size
            if total_uncompressed > max_extracted_bytes:
                raise RuntimeError(f"ZIP uncompressed size exceeds limit ({max_extracted_bytes} bytes)")
        zf.extractall(dest)


def find_printable_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in SUPPORTED_MODEL_SUFFIXES:
            if "__MACOSX" in p.parts:
                continue
            files.append(p)
    return sorted(files, key=lambda p: (len(p.parts), p.name.lower()))


def select_model(downloaded: Path, job_dir: Path, preferred: str | None = None, max_extracted_bytes: int = DEFAULT_MAX_EXTRACTED_BYTES, max_zip_files: int = DEFAULT_MAX_ZIP_FILES) -> Path:
    suffix = downloaded.suffix.lower()
    if suffix in {".gcode", ".gc", ".bgcode"}:
        raise RuntimeError("Refusing to print downloaded G-code. Download source model files only.")
    if suffix in SUPPORTED_MODEL_SUFFIXES:
        return downloaded
    if suffix != ".zip":
        raise RuntimeError(f"Unsupported download type: {downloaded}")

    extract_dir = job_dir / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)
    safe_extract_zip(downloaded, extract_dir, max_extracted_bytes=max_extracted_bytes, max_files=max_zip_files)
    candidates = find_printable_files(extract_dir)
    (job_dir / "candidates.txt").write_text("\n".join(str(p) for p in candidates), encoding="utf-8")

    if not candidates:
        raise RuntimeError(f"No STL/3MF/OBJ files found in {downloaded}")
    if preferred:
        preferred_l = preferred.lower()
        matches = [p for p in candidates if preferred_l in p.name.lower() or preferred_l in str(p).lower()]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise RuntimeError("--preferred matched multiple files; use a more specific substring")
    if len(candidates) == 1:
        return candidates[0]

    listing = "\n".join(f"  {i + 1}. {p.relative_to(extract_dir)}" for i, p in enumerate(candidates))
    raise RuntimeError("Archive contains multiple printable files; choose one explicitly with --preferred.\n" + listing)


def verify_gcode(gcode: Path, allow_calibration: bool) -> None:
    if not gcode.is_file() or gcode.stat().st_size < 100:
        raise RuntimeError(f"Slicer did not produce a valid G-code file: {gcode}")
    text = gcode.read_text(errors="ignore")[:300000]
    if not allow_calibration and "BED_MESH_CALIBRATE" in text:
        raise RuntimeError("Refusing to print: sliced G-code contains BED_MESH_CALIBRATE")


def gentle_preflight(ip: str) -> None:
    curl = run(["curl", "-s", "--connect-timeout", "5", f"http://{ip}/"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if curl.returncode != 0:
        raise RuntimeError(f"Printer HTTP service is not reachable at {ip}")
    nc = run(["nc", "-zv", "-w", "3", ip, "3030"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if nc.returncode != 0:
        raise RuntimeError(f"Printer WebSocket port 3030 is not reachable at {ip}")


def env_default(name: str, fallback: str | None = None) -> str | None:
    return os.environ.get(name) or fallback


def env_int(name: str, fallback: int) -> int:
    value = os.environ.get(name)
    if value is None or value == "":
        return fallback
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer, got {value!r}") from exc


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Download/select/slice/print for an Elegoo Centauri Carbon-class printer.")
    p.add_argument("source", help="Local model/archive file or URL supported by download-model-link.py")
    p.add_argument("--preferred", help="Substring to choose one model file when archive has multiple candidates")
    p.add_argument("--printer-filename", help="Filename to use on the printer; defaults to selected model stem + .gcode")
    p.add_argument("--ip", default=env_default("PRINTER_IP"), help="Printer IP; can also use PRINTER_IP")
    p.add_argument("--mainboard", default=env_default("PRINTER_MAINBOARD_ID"), help="Mainboard ID; can also use PRINTER_MAINBOARD_ID")
    p.add_argument("--plate-type", type=int, choices=(0, 1), default=env_int("PRINTER_PLATFORM_TYPE", 0), help="0=textured/high-temp, 1=smooth/low-temp")
    p.add_argument("--job-root", default=str(Path("/tmp/elegoo-centauri-print")), help="Directory for per-print job folders")
    p.add_argument("--max-download-mb", type=int, default=500, help="Maximum local/downloaded source file size in MB")
    p.add_argument("--max-extracted-mb", type=int, default=1024, help="Maximum ZIP uncompressed size in MB")
    p.add_argument("--max-zip-files", type=int, default=5000, help="Maximum number of files allowed in a ZIP")
    p.add_argument("--start", "--yes", dest="start", action="store_true", help="Actually upload and start printing; omitted means stop after slicing")
    p.add_argument("--download-only", action="store_true", help="Stop after resolving and selecting a model file")
    p.add_argument("--slice-only", action="store_true", help="Download and slice, but do not upload/start print")
    p.add_argument("--skip-printer-preflight", action="store_true", help="Only for debugging; normal printing should preflight printer")
    p.add_argument("--allow-calibration", action="store_true", help="Allow sliced G-code containing BED_MESH_CALIBRATE")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if not args.download_only and not args.slice_only and args.start:
        if not args.ip:
            raise RuntimeError("Missing printer IP. Set PRINTER_IP or pass --ip.")
        if not args.mainboard:
            raise RuntimeError("Missing mainboard ID. Set PRINTER_MAINBOARD_ID or pass --mainboard.")

    dl_cmd = [
        sys.executable,
        str(DOWNLOADER),
        args.source,
        "--job-root",
        args.job_root,
        "--max-download-mb",
        str(args.max_download_mb),
    ]
    dl = run(dl_cmd, stdout=subprocess.PIPE, stderr=sys.stderr)
    if dl.returncode != 0:
        return dl.returncode
    result = json.loads(dl.stdout)
    downloaded = Path(result["downloaded_path"])
    job_dir = Path(result["job_dir"])
    model = select_model(
        downloaded,
        job_dir,
        args.preferred,
        max_extracted_bytes=args.max_extracted_mb * 1024 * 1024,
        max_zip_files=args.max_zip_files,
    )
    print(json.dumps({"job_dir": str(job_dir), "downloaded_path": str(downloaded), "selected_model": str(model)}, indent=2))

    if args.download_only:
        return 0

    gcode_out = job_dir / "gcode"
    gcode_out.mkdir(parents=True, exist_ok=True)
    if SLICER_PY.is_file():
        sliced = run([sys.executable, str(SLICER_PY), str(model), str(gcode_out)])
    else:
        sliced = run(["bash", str(SLICER_SH), str(model), str(gcode_out)])
    if sliced.returncode != 0:
        return sliced.returncode
    gcode = gcode_out / "plate_1.gcode"
    verify_gcode(gcode, allow_calibration=args.allow_calibration)

    final_name = safe_name(args.printer_filename or (model.stem + ".gcode"), "model.gcode")
    final_gcode = job_dir / final_name
    shutil.copy2(gcode, final_gcode)
    print(f"Sliced G-code: {final_gcode}")

    if args.slice_only or not args.start:
        if not args.start:
            print("Dry run complete. Re-run with --start (or --yes) to upload and start printing.")
        return 0

    if not args.skip_printer_preflight:
        gentle_preflight(args.ip)

    subprocess.run(["pkill", "-x", "ElegooSlicer"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    printed = run([
        "/usr/bin/python3",
        str(WS_PRINT),
        str(final_gcode),
        final_name,
        "--ip",
        args.ip,
        "--mainboard",
        args.mainboard,
        "--plate-type",
        str(args.plate_type),
    ])
    return printed.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
