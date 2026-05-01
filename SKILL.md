---
name: elegoo-centauri-carbon-printing
description: Slice and print STL/3MF/OBJ files or supported model links on an Elegoo Centauri Carbon printer.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [3d-printing, elegoo, centauri-carbon, stl, automation]
    related_skills: []
---

# Elegoo Centauri Carbon Printing

Use this skill when the user provides a `.stl`, `.3mf`, `.obj`, `.zip`, direct model-file URL, or supported model-page link and asks to slice or print it on an Elegoo Centauri Carbon-class printer.

This public version keeps private printer details out of the skill. Configure printer-specific values through environment variables or command-line flags.

## Included Helper Scripts

This skill is designed to be published with these files:

```text
scripts/download-model-link.py   # direct model-file URLs and supported simple model links
scripts/print-from-link.py       # download/select/slice/upload/start wrapper
scripts/slice-cli.sh             # ElegooSlicer CLI wrapper
scripts/ws-print.py              # upload G-code and send SDCP start-print command
```

Make scripts executable after copying them into a repository:

```bash
python3 -m pip install -r requirements.txt
chmod +x scripts/*.py scripts/*.sh
```

## Required Local Configuration

Set these values in your shell profile, `.env`, or pass equivalent command-line flags:

```bash
export PRINTER_IP="<printer-ip>"
export PRINTER_MAINBOARD_ID="<mainboard-id>"
export PRINTER_PLATFORM_TYPE="0"   # 0=textured/high-temp plate, 1=smooth/low-temp plate
```

Optional slicer overrides:

```bash
export ELEGOO_SLICER="/Applications/ElegooSlicer.app/Contents/MacOS/ElegooSlicer"
export ELEGOO_PROFILE_DIR="/Applications/ElegooSlicer.app/Contents/Resources/profiles/Elegoo"
export ELEGOO_PRINTER_FAMILY="ECC"  # use the family that matches your printer, e.g. ECC or ECC2
export MACHINE_PRESET="Elegoo Centauri Carbon 0.4 nozzle.json"
export PROCESS_PRESET="0.20mm Standard @Elegoo CC 0.4 nozzle.json"
export FILAMENT_PRESET="Elegoo PLA @ECC.json"
```

## Core Rules

- Never print downloaded third-party G-code directly. Always slice source model files locally.
- Use the printer/preset family that matches the actual machine. Do not silently switch between ECC and ECC2 presets.
- Do not run bed leveling, mesh calibration, or flow calibration unless the user explicitly asks.
- Auto-orient models before slicing when possible. Prefer a stable large flat base and minimal/hidden supports.
- Avoid aggressive printer probing. Embedded printer firmware can be fragile. Never use port scans or rapid repeated probes.
- If a model-page link requires login or interactive download, ask the user for the downloaded ZIP/STL/3MF/OBJ and continue from the local file.
- Real printing requires an explicit `--start`/`--yes` flag in the wrapper. Without it, the wrapper stops after slicing.
- Use only on a trusted LAN and never expose printer HTTP/WebSocket ports to the public internet.
- Confirm the printer bed is clear and supervise the first layer.

## Recommended Workflows

### Print from a local file

```bash
python3 scripts/print-from-link.py /path/to/model.stl
python3 scripts/print-from-link.py /path/to/model.zip --preferred "main-part"
```

These commands are dry runs by default: they download/select/slice but do not upload or start the printer. Add `--start` only after confirming the bed, material, plate, and preset:

```bash
python3 scripts/print-from-link.py /path/to/model.stl --start
```

### Print from a direct downloadable URL

```bash
python3 scripts/print-from-link.py "https://example.com/model.stl"
python3 scripts/print-from-link.py "https://example.com/model.zip" --preferred "main-part"
```

### Download or slice only

```bash
python3 scripts/print-from-link.py "<url-or-local-file>" --download-only
python3 scripts/print-from-link.py "<url-or-local-file>" --slice-only
python3 scripts/download-model-link.py "<url>"
```

Expected wrapper behavior:
1. Download or locate a source model file.
2. Safely extract ZIPs, rejecting unsafe paths and executable/script/G-code contents.
3. Select the only printable source file automatically.
4. If multiple printable files exist, stop and ask/choose with `--preferred`; do not guess.
5. Slice locally with matching printer presets.
6. Verify generated G-code does not contain unwanted calibration commands such as `BED_MESH_CALIBRATE`.
7. Stop after slicing unless `--start`/`--yes` is present.
8. With `--start`, upload and start the print with the printer workflow.

## Link Handling

The included public downloader intentionally stays simple and safe:

- Accepts local files.
- Accepts direct downloadable `.zip`, `.stl`, `.3mf`, and `.obj` URLs.
- Supports Thingiverse thing IDs through the public ZIP endpoint when available.
- Does not automate browser sessions, scrape private APIs, bypass login pages, or reverse-engineer signed download URLs.
- Enforces source download/local-file size limits. The wrapper also enforces ZIP uncompressed-size and file-count limits.

For sites that require an interactive download flow, have the user download the model archive normally and provide the local file path.

## Preflight Before Printing

Skip printer checks for download-only or slice-only tasks. Before uploading/printing:

1. Gentle HTTP check:
   ```bash
   curl -s --connect-timeout 5 "http://${PRINTER_IP}/"
   ```
2. Gentle WebSocket port check:
   ```bash
   nc -zv -w 3 "${PRINTER_IP}" 3030
   ```
3. Kill stale slicer processes if needed:
   ```bash
   kill $(pgrep ElegooSlicer) 2>/dev/null
   ```

If ping works but HTTP/3030 are closed, the printer may need a power cycle. Ask the user before repeated checks.

## Slicing

Prefer the included helper:

```bash
bash scripts/slice-cli.sh /path/to/model.stl /tmp/ecc-gcode
```

After slicing, verify unwanted calibration commands are absent:

```bash
grep -n "BED_MESH_CALIBRATE" /tmp/ecc-gcode/plate_1.gcode
```

It should return no matches unless the user explicitly requested that calibration.

This is a limited guard, not a complete G-code safety audit.

## Upload and Start Print

Use the included helper:

```bash
/usr/bin/python3 scripts/ws-print.py /tmp/ecc-gcode/plate_1.gcode --ip "$PRINTER_IP" --mainboard "$PRINTER_MAINBOARD_ID"
```

Or use the full wrapper with explicit start confirmation:

```bash
python3 scripts/print-from-link.py /path/to/model.stl --start
```

Printer protocol defaults for Centauri Carbon-class printers:
- HTTP upload endpoint: `POST /uploadFile/upload`
- WebSocket: `ws://<printer-ip>:3030/websocket`

Correct upload method:
- Multipart chunked upload to `/uploadFile/upload`
- Fields: `Check`, `S-File-MD5`, `Offset`, `Uuid`, `TotalSize`, `File`
- Max chunk size: 1 MB
- Reuse one upload UUID for all chunks

Correct start-print method:
- Send one SDCP `Cmd: 128` message after upload.
- Include `Calibration_switch: 0` unless calibration was explicitly requested.
- Include `Tlp_Switch: 0`, `slot_map: []`, and `StartLayer: 0` unless your printer/software requires different values.
- Do not send extra probe or terminate-file messages.

## Common Pitfalls

- Do not use `/upload`, `/upload/sdcard`, or `/upload/udisk` unless you have confirmed those endpoints are correct for your printer/software stack.
- Do not mix printer-family presets, such as ECC vs ECC2, without verifying the target machine.
- Do not leave unwanted calibration commands in generated G-code.
- Do not run network scans against the printer.
- Do not print supplied/downloaded G-code directly.
- Do not assume a virtual environment can reach printer networking correctly; use system Python for low-level WebSocket helpers if needed.
- Do not omit `--start` and assume a print has begun; default wrapper behavior is slice-only dry run.

## Release Checklist

Before publishing this skill:

- [ ] Include the four helper scripts under `scripts/`.
- [ ] Keep real printer IPs, hostnames, mainboard IDs, usernames, email addresses, and local absolute paths out of the repository.
- [ ] Verify examples use placeholders or environment variables.
- [ ] Confirm the commands match the scripts included in the public repository.
- [ ] Test with a harmless small model before trusting a fully automated print workflow.
