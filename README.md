# Elegoo Centauri Carbon Printing Skill

A public Hermes skill for slicing and printing STL/3MF/OBJ files on an Elegoo Centauri Carbon-class printer.

The skill includes helper scripts for:

- resolving local files and simple/direct model downloads
- safely extracting ZIP archives
- selecting printable model files
- slicing with ElegooSlicer CLI presets
- uploading G-code with `/uploadFile/upload`
- starting a print with a single SDCP `Cmd: 128` WebSocket message

## Files

```text
SKILL.md
scripts/download-model-link.py
scripts/print-from-link.py
scripts/slice-cli.sh
scripts/ws-print.py
```

## Setup

Clone the repository and make scripts executable:

```bash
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

Print from a local file:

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
- By default, the wrapper refuses sliced G-code containing `BED_MESH_CALIBRATE`.
- Avoid aggressive network probing of embedded printer firmware.

## Requirements

- macOS with ElegooSlicer installed for the default `slice-cli.sh` configuration
- Python 3
- `requests` Python package for `download-model-link.py`
- `curl` and `nc` for gentle preflight checks

## License

MIT
