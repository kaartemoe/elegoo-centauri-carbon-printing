#!/usr/bin/env python3
"""Slice a model for an Elegoo Centauri Carbon-class printer using ElegooSlicer CLI.

Cross-platform Python wrapper that replaces slice-cli.sh.
Supports macOS, Linux, and Windows.

Usage:
    python3 scripts/slice-cli.py <model.stl|model.3mf|model.obj> [output_dir]

Override with environment variables:
    ELEGOO_SLICER          Path to ElegooSlicer executable
    ELEGOO_PROFILE_DIR     Path to ElegooSlicer profiles directory
    ELEGOO_PRINTER_FAMILY  Printer family (default: ECC)
    MACHINE_PRESET         Machine preset JSON filename
    PROCESS_PRESET         Process preset JSON filename
    FILAMENT_PRESET        Filament preset JSON filename
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def detect_slicer_path() -> str:
    """Detect the default ElegooSlicer path based on the current platform."""
    system = platform.system()
    if system == "Darwin":
        return "/Applications/ElegooSlicer.app/Contents/MacOS/ElegooSlicer"
    elif system == "Windows":
        # Common Windows install paths
        for candidate in [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "ElegooSlicer" / "ElegooSlicer.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "ElegooSlicer" / "ElegooSlicer.exe",
        ]:
            if candidate.is_file():
                return str(candidate)
        return r"C:\Program Files\ElegooSlicer\ElegooSlicer.exe"
    else:
        # Linux
        for candidate in ["/usr/bin/ElegooSlicer", "/usr/local/bin/ElegooSlicer"]:
            if Path(candidate).is_file():
                return candidate
        return "/usr/bin/ElegooSlicer"


def detect_profile_dir() -> str:
    """Detect the default ElegooSlicer profiles directory based on the current platform."""
    system = platform.system()
    if system == "Darwin":
        return "/Applications/ElegooSlicer.app/Contents/Resources/profiles/Elegoo"
    elif system == "Windows":
        for candidate in [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "ElegooSlicer" / "resources" / "profiles" / "Elegoo",
            Path(os.environ.get("LOCALAPPDATA", "")) / "ElegooSlicer" / "resources" / "profiles" / "Elegoo",
        ]:
            if candidate.is_dir():
                return str(candidate)
        return str(Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "ElegooSlicer" / "resources" / "profiles" / "Elegoo")
    else:
        for candidate in [
            "/usr/share/ElegooSlicer/resources/profiles/Elegoo",
            "/usr/local/share/ElegooSlicer/resources/profiles/Elegoo",
        ]:
            if Path(candidate).is_dir():
                return candidate
        return "/usr/share/ElegooSlicer/resources/profiles/Elegoo"


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def main() -> int:
    if len(sys.argv) < 2:
        eprint("Usage: slice-cli.py <model.stl|model.3mf|model.obj> [output_dir]")
        return 1

    model = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.environ.get("TEMP", os.environ.get("TMPDIR", "/tmp")))

    slicer = os.environ.get("ELEGOO_SLICER", detect_slicer_path())
    profile_dir = os.environ.get("ELEGOO_PROFILE_DIR", detect_profile_dir())
    printer_family = os.environ.get("ELEGOO_PRINTER_FAMILY", "ECC")

    machine_preset = os.environ.get("MACHINE_PRESET", "Elegoo Centauri Carbon 0.4 nozzle.json")
    process_preset = os.environ.get("PROCESS_PRESET", "0.20mm Standard @Elegoo CC 0.4 nozzle.json")
    filament_preset = os.environ.get("FILAMENT_PRESET", "Elegoo PLA @ECC.json")

    machine_path = Path(profile_dir) / "machine" / printer_family / machine_preset
    process_path = Path(profile_dir) / "process" / printer_family / process_preset
    filament_path = Path(profile_dir) / "filament" / printer_family / filament_preset

    for p in [Path(slicer), machine_path, process_path, filament_path, Path(model)]:
        if not p.is_file():
            eprint(f"ERROR: Not found: {p}")
            return 1

    os.makedirs(outdir, exist_ok=True)

    gcode_output = Path(outdir) / "plate_1.gcode"
    if gcode_output.exists():
        gcode_output.unlink()

    logfile = Path(outdir) / "elegoo-slicer.log"

    print(f"Slicing {model}...")
    print(f"  Printer family: {printer_family}")
    print(f"  Machine: {machine_preset}")
    print(f"  Process: {process_preset}")
    print(f"  Filament: {filament_preset}")
    print(f"  Output: {outdir}/")

    cmd = [
        slicer,
        "--load-settings", str(machine_path),
        "--load-settings", str(process_path),
        "--load-filaments", str(filament_path),
        "--slice", "1",
        "--outputdir", outdir,
        model,
    ]

    with open(logfile, "w") as lf:
        result = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT)

    # Show relevant log lines
    if logfile.is_file():
        log_text = logfile.read_text(errors="ignore")
        for line in log_text.splitlines():
            lower = line.lower()
            if any(kw in lower for kw in ["slicing result exported", "error", "exit", "exporting g-code"]):
                print(line)

    if gcode_output.is_file():
        size = gcode_output.stat().st_size
        print(f"SUCCESS: {gcode_output} ({size} bytes)")
        return 0
    else:
        eprint("ERROR: No output gcode produced.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
