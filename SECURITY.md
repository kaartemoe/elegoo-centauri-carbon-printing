# Security Policy

This project controls physical 3D printer hardware over a local network. Treat it as a hardware-control tool, not a harmless file converter.

## Supported Use

- Use only on a trusted LAN.
- Do not expose printer HTTP or WebSocket ports to the public internet.
- Keep printer IPs, mainboard IDs, and local environment values out of public issues and logs.
- Supervise the first layer and confirm the bed is clear before starting a print.
- Confirm material, filament profile, build plate, nozzle, and slicer preset before using `--start`.

## Reporting Issues

Please open a GitHub issue for non-sensitive bugs.

For security-sensitive reports, avoid posting private printer identifiers, local IPs, or logs containing credentials. If a private contact method is not listed on the repository, open a minimal issue asking for a private disclosure channel.

## Known Risk Boundaries

- The Elegoo LAN protocol used here is plain HTTP/WebSocket and may not authenticate clients.
- The scripts include safety checks, but they do not perform a complete G-code safety audit.
- Automation can damage hardware or property if used with incorrect presets, unsafe models, or an uncleared printer bed.
