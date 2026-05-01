# Changelog

## Unreleased

- Require explicit `--start`/`--yes` before uploading and starting a print from `print-from-link.py`.
- Add download and ZIP extraction size/file-count limits.
- Stream G-code upload chunks instead of reading the whole file into memory.
- Remove stale `plate_1.gcode` before slicing and preserve slicer logs.
- Add tests, CI, requirements, and public hardware safety documentation.
