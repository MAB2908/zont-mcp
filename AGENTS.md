# AGENTS.md — Working Guide for AI Agents

**[Русская версия](AGENTS.ru.md)**

This document is written for AI models and autonomous agents that operate the
`zont-mcp` MCP server — either by installing and configuring it, or by using its
tools at runtime. Human-oriented documentation: [README.md](README.md).

---

## 1. What you are operating

`zont-mcp` is a local MCP (Model Context Protocol) server exposing 38 tools for the
ZONT heating ecosystem (BAXI Connect+ and compatible controllers) through the official
ZONT cloud API. It controls real heating equipment in a real home. Treat every write
tool as a physical-world action: switching modes changes the boiler's behaviour.

Tool groups: devices & state (5), heating control (6), I/O & guard (6),
history & events (6), analytics (3), configuration (6), commands & archives (6).

## 2. Installation (if you are setting it up)

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
```

Requires Python 3.11+. After installation the `zont-mcp` console command exists;
`python src/server.py` is equivalent.

## 3. Configuration (if you are setting it up)

Credentials come **only** from environment variables or a `.env` file in the project
root (template: `.env.example`). Required values:

| Variable | Meaning |
|----------|---------|
| `ZONT_CLIENT_EMAIL` | ZONT account email — **required** |
| `ZONT_TOKEN` | permanent API token — preferred |
| `ZONT_LOGIN` / `ZONT_PASSWORD` | only for one-time token retrieval |
| `ZONT_DEVICES_CACHE_TTL` | optional, device-list cache seconds (default 30) |

Token retrieval flow: set login+password, leave token empty, start the server once —
the token is printed to stderr; persist it as `ZONT_TOKEN`, then remove the password.
The server exits immediately with a stderr explanation if credentials are missing or
invalid. Client connection snippets (Claude Desktop, Claude Code, Cursor, VS Code):
see [README.md](README.md#connecting-an-mcp-client).

Verification that the setup works: call `get_devices` — it must return a JSON array
of devices.

## 4. Runtime protocol — how to work with the tools

### 4.1 Always start with discovery

`get_devices` → take `device_id`. Then `get_heating_circuits` → `circuit_id` and the
available `mode_id` values. Never guess identifiers: they are account-specific.
Cache them for the conversation; the device list changes rarely.

### 4.2 Prefer composite read tools

For "how is everything?" questions use `get_system_summary` (one call returns the
whole picture) instead of chaining five narrow tools. For "is something wrong?" use
`diagnose_heating` — it already encodes the known failure signatures (lost boiler-bus
connection, mode reset after controller reboot, low water pressure, dead radio
sensors, guard alarms).

### 4.3 Rate limit and caching

The ZONT API allows one request per second; the client enforces this automatically —
you do not need to throttle. The device list is cached for 30 s (configurable);
any write invalidates the cache. History tools accept `max_points` (default 500,
0 = unlimited) and mark thinned series with `"thinned": true` — keep the default
to avoid oversized responses.

### 4.4 Writing commands (mode, temperature, relay, guard)

Command tools (`set_heating_mode`, `set_heating_mode_all`, `set_target_temperature`,
`set_temporary_heating_mode`, `reset_temporary_heating_mode`, `run_scenario`,
`change_web_element`, `set_relay`, `set_io_port_value`, `set_guard_zone`,
`send_custom_command`) send a cloud command with guaranteed delivery. The response
`ok` field means the command was **accepted by the cloud**, not necessarily executed
yet — the controller confirms asynchronously. To verify execution, re-read state
(`get_device_state`) or check the event journal (`get_events`, executed commands
appear with author `API: <login>`).

Notes:
- `set_target_temperature` is a manual override with priority over the current mode;
  it lasts until the next mode switch.
- A circuit is turned on/off only by switching its mode (mode "Off"/"Antifreeze"
  effectively stops heating).
- The active mode of a circuit can reset to none after every controller reboot —
  `diagnose_heating` detects this; fix with `set_heating_mode`.

### 4.5 Writing configuration (circuit/mode/sensor settings, weather curve)

Configuration tools (`update_heating_circuit_settings`, `update_heating_mode_settings`,
`update_sensor_settings`, `update_weather_curve`) work differently — they rewrite the
whole z3k config via `save_z3k_config`, exactly like the official web application:

1. **Read first**: `get_config` (or `get_heating_circuits`) to learn field names,
   current values and valid ranges.
2. **Write**: pass only the fields to change.
3. **Verify**: the tool itself re-reads the config and returns `"before"`, `"after"`
   and `"ok"` (true only if the change is confirmed). The write cycle takes
   3–20 seconds; do not parallelise other calls into it.
4. **Backup**: every write saves the previous config to `zont_config_backups/` and
   returns `backup_file` in the response.

If `"ok": false` — the server accepted the request but the field did not change:
check the field name and its allowed range (e.g. for a boiler circuit
`water_min_temperature` accepts 0–40).

Weather curves live in the `pzas` config section; points are given in °C as
`[outdoor, supply]` pairs, the tool handles the internal `round(10×t + 2730)`
encoding itself. Creating new curves is not supported — only editing existing ones.

### 4.6 Reading history

History tools return time series as `readings: [{ts, value}]` with Unix timestamps
(UTC) already decoded from the internal delta-time format. Boiler telemetry keys:
`bt` (flow temp), `cs` (supply setpoint), `rml` (burner modulation %), `ds` (DHW
setpoint), `s` (status flags list: `ch`, `dhw`, `fl`/`flame`). An `ok=false` API
response with `error=0` means "no data accumulated for this type" — the tools report
it as a note, not an error.

## 5. Task → tool map

| Task | Tools |
|------|-------|
| Discover devices, get ids | `get_devices` |
| Overall "how is home" | `get_system_summary` |
| Find a problem | `diagnose_heating`, then `get_boiler_errors`, `get_events` |
| Check one sensor / all sensors | `get_sensors` |
| Change temperature now | `set_target_temperature` |
| Change schedule behaviour permanently | mode settings: `update_heating_mode_settings` (or web cabinet) |
| Leave for a week | `set_heating_mode_all` (economy mode) or `set_temporary_heating_mode` |
| Boiler behaviour analysis | `get_boiler_history` + `get_energy_analysis` |
| Comfort optimisation | `get_temperature_history` + `update_heating_circuit_settings` (hysteresis, delays) + `update_weather_curve` |
| Security | `get_guard_zones`, `set_guard_zone` |
| Custom buttons/scenarios | `get_custom_controls`, `send_custom_command`, `run_scenario`, `change_web_element` |
| Export raw data | `generate_data_archive` → `download_data_archive` |

## 6. Hard limitations (do not work around)

- **DHW temperature control does not exist** in the current z3k command protocol.
  `set_dhw_temperature` and `update_mode_temperatures` return an explicit
  "not supported" explanation — relay that to the user; do not attempt alternative
  write paths for these.
- **Creating new config objects** (new circuit, mode, sensor, curve) is not
  supported — direct the user to the web cabinet. Editing existing objects works.
- **Local device protocol** (register commands over USB) is out of scope.
- Dangerous firmware commands (restart, delete object, SMS/call, radio pairing,
  service tests) are deliberately absent — do not try to reach them through
  `set_io_port_value` or raw command mechanisms.

## 7. Confidentiality rules

- Never echo the values of `ZONT_TOKEN`, `ZONT_LOGIN`, `ZONT_PASSWORD` into chat,
  logs or documents. Saying "the variable is set" is enough.
- `get_config` masks device passwords as `***` by default. Use
  `reveal_secrets: true` only when the user explicitly asks for local recovery —
  and never copy revealed values into files or messages.
- Files in `zont_config_backups/` contain real device passwords; they are for local
  recovery only.
- Downloaded archives (`zont_archives/`) contain the user's personal telemetry.

## 8. Troubleshooting

| Symptom | Cause / action |
|---------|----------------|
| Server exits at start, stderr mentions credentials | Missing/invalid `ZONT_CLIENT_EMAIL` + `ZONT_TOKEN` (or login/password) |
| `Устройство <id> не найдено` | Wrong `device_id` — call `get_devices` |
| Tool returns `Ошибка API: ...` | Cloud rejected the request; the message carries the API's own text |
| Write returns `ok:false` after retries | Field name or range invalid — re-read config, check allowed values |
| Boiler fields empty | No digital bus adapter configured, or boiler model doesn't transmit them |
| History returns note about `ok=false (error=0)` | Data type not accumulated for this device/tariff |

Tool descriptions embedded in the server (docstrings) are authoritative and in
Russian; this guide and [references/tools-reference.md](references/tools-reference.md)
mirror them in English.
