# Example: ZONT API client directly from Python

**[Русская версия](README.ru.md)**

Use the API client class itself — no MCP server, no AI — for scripts, exports
and integrations. The example prints a compact heating summary.

## Steps

```bash
# 1. Install the package (anywhere)
pip install zont-mcp            # or: pip install -e /path/to/zont-mcp

# 2. Set credentials
export ZONT_CLIENT_EMAIL=your@email.com    # Windows: set ZONT_CLIENT_EMAIL=...
export ZONT_TOKEN=your_token

# 3. Run
python check_heating.py          # optional argument: device_id
```

## Expected output

```
Device: Home (id 100000)
Firmware: 678

Sensors:
  Hall: 21.4 °C
  Street (radio): -2.1 °C, battery 2.9 V, ok=True

Circuits:
  Boiler circuit: mode Comfort, target 21.5 °C, setpoint 55 °C

Boiler:
  Boiler adapter (BAXI): flow 54.2 °C, setpoint 55 °C, modulation 34 %
  flags: ['ch', 'flame'], faults: none
```

## What to explore next

- `ZontClient` methods map to the ZONT API: `get_devices`, `load_data`,
  `send_z3k_command`, `save_z3k_config`, `get_events`, …
- The client enforces the API rate limit (1 request/second) automatically.
- API method reference: [references/api-methods.md](../../references/api-methods.md)
