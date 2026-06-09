# Elegoo Centauri Carbon Printing Skill

A public Hermes skill for slicing and printing STL/3MF/OBJ files on an Elegoo Centauri Carbon-class printer.

The skill includes helper scripts for:

- resolving local files and simple/direct model downloads
- safely extracting ZIP archives
- selecting printable model files
- slicing with ElegooSlicer CLI presets
- uploading G-code with `/uploadFile/upload`
- starting a print with a single SDCP `Cmd: 128` WebSocket message

## Architecture

```
                  ┌─────────────────────┐
                  │   User / AI Agent   │
                  └──────────┬──────────┘
                             │  URL, local file, or Thingiverse link
                             ▼
                  ┌─────────────────────┐
                  │  print-from-link.py │  ← Main orchestrator
                  │  (dry-run default)  │
                  └──┬──────┬───────┬───┘
                     │      │       │
          ┌──────────▼┐  ┌──▼────┐  ├──────────────┐
          │ download-  │  │slice- │  │  ws-print.py │
          │ model-     │  │cli.sh │  │  (upload +   │
          │ link.py    │  │       │  │   SDCP start)│
          └────────────┘  └───────┘  └──────┬───────┘
                                            │
                                     ┌──────▼───────┐
                                     │   Printer    │
                                     │ HTTP + WS    │
                                     │ :3030        │
                                     └──────────────┘
```

**Pipeline flow:** Source → Download/Validate → Select Model → Slice → Verify G-code → Upload → Start Print

## Files

```text
SKILL.md
scripts/download-model-link.py
scripts/print-from-link.py
scripts/slice-cli.sh
scripts/ws-print.py
```

## Setup

Clone the repository and install dependencies:

```bash
python3 -m pip install -r requirements.txt
chmod +x scripts/*.py scripts/*.sh
```

Configure your printer details:

```bash
export PRINTER_IP="<printer-ip>"
export PRINTER_MAINBOARD_ID="<mainboard-id>"
export PRINTER_PLATFORM_TYPE="0"   # 0=textured/high-temp plate, 1=smooth/low-temp plate
```

Optional slicer overrides:

```bash
export ELEGOO_SLICER="/Applications/ElegooSlicer.app/Contents/MacOS/ElegooSlicer"
export ELEGOO_PROFILE_DIR="/Applications/ElegooSlicer.app/Contents/Resources/profiles/Elegoo"
export ELEGOO_PRINTER_FAMILY="ECC"
export MACHINE_PRESET="Elegoo Centauri Carbon 0.4 nozzle.json"
export PROCESS_PRESET="0.20mm Standard @Elegoo CC 0.4 nozzle.json"
export FILAMENT_PRESET="Elegoo PLA @ECC.json"
```

## Usage

Dry-run slice from a local file. This does not upload or start the printer:

```bash
python3 scripts/print-from-link.py /path/to/model.stl
```

Print from a ZIP archive containing one printable file:

```bash
python3 scripts/print-from-link.py /path/to/model.zip
```

If an archive contains multiple printable files, choose one explicitly:

```bash
python3 scripts/print-from-link.py /path/to/model.zip --preferred "main-part"
```

Actually upload and start printing by adding the explicit `--start` flag:

```bash
python3 scripts/print-from-link.py /path/to/model.stl --start
```

Slice without uploading:

```bash
python3 scripts/print-from-link.py /path/to/model.stl --slice-only
```

Upload/start an already-sliced G-code file:

```bash
/usr/bin/python3 scripts/ws-print.py /path/to/model.gcode --ip "$PRINTER_IP" --mainboard "$PRINTER_MAINBOARD_ID"
```

## Safety Notes

- Do not print downloaded third-party G-code directly.
- The wrapper refuses `.gcode`, `.gc`, and `.bgcode` as downloaded inputs.
- ZIP extraction rejects unsafe paths and executable/script/G-code contents.
- Downloads and ZIP extraction have size/file-count limits to reduce ZIP-bomb and disk-fill risk.
- By default, the wrapper refuses sliced G-code containing `BED_MESH_CALIBRATE`.
- Avoid aggressive network probing of embedded printer firmware.
- Use only on a trusted LAN; do not expose printer HTTP/WebSocket ports to the public internet.
- Confirm the bed is clear, the first layer is supervised, and filament/plate/preset choices match the actual printer setup.
- The G-code check is a limited guard, not a complete G-code safety audit.

## Troubleshooting

| Problem | Possible Cause | Solution |
|---------|---------------|----------|
| `Printer HTTP service is not reachable` | Printer off, wrong IP, or firewall | Verify IP, power cycle printer, check LAN connectivity |
| `WebSocket port 3030 is not reachable` | Printer firmware not ready | Wait 30s after power-on, then retry |
| `No output gcode produced` | Wrong slicer path or preset | Verify `ELEGOO_SLICER` path; check `elegoo-slicer.log` |
| `Upload chunk failed: HTTP 4xx` | Printer storage full or busy | Clear printer storage; ensure no print is running |
| `Printer rejected start command` | Wrong mainboard ID or plate type | Double-check `PRINTER_MAINBOARD_ID` and `PRINTER_PLATFORM_TYPE` |
| `ZIP contains too many files` | Archive exceeds 5000-file limit | Re-download or manually extract the needed model |
| `Refusing to print downloaded G-code` | Safety guard working as intended | Download the source STL/3MF/OBJ instead of G-code |
| `BED_MESH_CALIBRATE` refused | Slicer profile includes calibration | Use `--allow-calibration` if intentional |

## Requirements

- macOS with ElegooSlicer installed for the default `slice-cli.sh` configuration
- Python 3.10+
- `requests` Python package for `download-model-link.py`
- `curl` and `nc` for gentle preflight checks

## Development Checks

```bash
python3 -m pytest
python3 -m py_compile scripts/*.py
bash -n scripts/slice-cli.sh
```

## License

MIT
