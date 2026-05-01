#!/usr/bin/env bash
# Slice a model for an Elegoo Centauri Carbon-class printer using ElegooSlicer CLI.
#
# Usage:
#   slice-cli.sh <model.stl|model.3mf|model.obj> [output_dir]
#
# Default output: /tmp/plate_1.gcode
#
# Override with environment variables:
#   ELEGOO_SLICER          default: /Applications/ElegooSlicer.app/Contents/MacOS/ElegooSlicer
#   ELEGOO_PROFILE_DIR     default: /Applications/ElegooSlicer.app/Contents/Resources/profiles/Elegoo
#   ELEGOO_PRINTER_FAMILY  default: ECC
#   MACHINE_PRESET         default: Elegoo Centauri Carbon 0.4 nozzle.json
#   PROCESS_PRESET         default: 0.20mm Standard @Elegoo CC 0.4 nozzle.json
#   FILAMENT_PRESET        default: Elegoo PLA @ECC.json

set -euo pipefail

MODEL="${1:?Usage: slice-cli.sh <model.stl|model.3mf|model.obj> [output_dir]}"
OUTDIR="${2:-/tmp}"
SLICER="${ELEGOO_SLICER:-/Applications/ElegooSlicer.app/Contents/MacOS/ElegooSlicer}"
PROFILE_DIR="${ELEGOO_PROFILE_DIR:-/Applications/ElegooSlicer.app/Contents/Resources/profiles/Elegoo}"
PRINTER_FAMILY="${ELEGOO_PRINTER_FAMILY:-ECC}"

MACHINE_PRESET="${MACHINE_PRESET:-Elegoo Centauri Carbon 0.4 nozzle.json}"
PROCESS_PRESET="${PROCESS_PRESET:-0.20mm Standard @Elegoo CC 0.4 nozzle.json}"
FILAMENT_PRESET="${FILAMENT_PRESET:-Elegoo PLA @ECC.json}"

MACHINE_PATH="$PROFILE_DIR/machine/$PRINTER_FAMILY/$MACHINE_PRESET"
PROCESS_PATH="$PROFILE_DIR/process/$PRINTER_FAMILY/$PROCESS_PRESET"
FILAMENT_PATH="$PROFILE_DIR/filament/$PRINTER_FAMILY/$FILAMENT_PRESET"

for p in "$SLICER" "$MACHINE_PATH" "$PROCESS_PATH" "$FILAMENT_PATH" "$MODEL"; do
  if [ ! -f "$p" ]; then
    echo "ERROR: Not found: $p" >&2
    exit 1
  fi
done

mkdir -p "$OUTDIR"
rm -f "$OUTDIR/plate_1.gcode"
LOGFILE="$OUTDIR/elegoo-slicer.log"

echo "Slicing $MODEL..."
echo "  Printer family: $PRINTER_FAMILY"
echo "  Machine: $MACHINE_PRESET"
echo "  Process: $PROCESS_PRESET"
echo "  Filament: $FILAMENT_PRESET"
echo "  Output: $OUTDIR/"

"$SLICER" \
  --load-settings "$MACHINE_PATH" \
  --load-settings "$PROCESS_PATH" \
  --load-filaments "$FILAMENT_PATH" \
  --slice 1 \
  --outputdir "$OUTDIR" \
  "$MODEL" >"$LOGFILE" 2>&1

grep -E "Slicing result exported|error|Error|exit|Exporting G-code" "$LOGFILE" || true

if [ -f "$OUTDIR/plate_1.gcode" ]; then
  if stat -f%z "$OUTDIR/plate_1.gcode" >/dev/null 2>&1; then
    SIZE=$(stat -f%z "$OUTDIR/plate_1.gcode")
  else
    SIZE=$(stat -c%s "$OUTDIR/plate_1.gcode")
  fi
  echo "SUCCESS: $OUTDIR/plate_1.gcode ($SIZE bytes)"
else
  echo "ERROR: No output gcode produced." >&2
  exit 1
fi
