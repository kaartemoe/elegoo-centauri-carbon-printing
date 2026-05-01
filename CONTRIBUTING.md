# Contributing

Contributions are welcome, especially safety improvements, documentation fixes, and tests for additional printer/profile combinations.

## Development Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt pytest
```

## Checks

Run before submitting changes:

```bash
python3 -m pytest
python3 -m py_compile scripts/*.py
bash -n scripts/slice-cli.sh
```

## Safety Expectations

- Keep real printer IPs, mainboard IDs, credentials, and personal paths out of commits.
- Do not add automatic printing behavior that bypasses the explicit `--start` flag.
- Do not weaken ZIP/path traversal checks or downloaded G-code refusal.
- Document any new printer commands and their safety implications.
