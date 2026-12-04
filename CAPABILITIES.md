# ZontMCP capabilities — full overview

Version 1.3.2. This document describes everything the MCP server can do, the
mechanisms behind it, and its boundaries (what is not supported and why).

**[Русская версия](CAPABILITIES.ru.md)**

## How it works

ZontMCP is a local Model Context Protocol (MCP) server that connects an AI assistant
to the ZONT cloud. All data flows through exactly two endpoints:

- `https://my.zont.online/api` — public API: reading, commands, history, archives.
- `https://lk.zont-online.ru/api` — web-cabinet endpoint: **the only place where
  device configuration writes work** (`update_device` for scalar fields,
  `save_z3k_config` for configuration sections).

Both endpoints authenticate with a permanent token from the local `.env` file
(headers `X-ZONT-Client` + `X-ZONT-Token`). No passwords or session cookies are
stored.

## Tool groups (38 tools)

### 1. Devices & state (5)
`get_devices`, `get_device_state`, `get_heating_circuits`, `get_boiler_errors`,
`get_sensors` — device list, current state, circuits, boiler faults, all sensor
readings.

### 2. Heating control (6)
- `set_heating_mode` — mode in one circuit (`SelectHeatingModeForCircuit`).
- `set_heating_mode_all` — mode in all circuits (`SelectHeatingMode`).
- `set_target_temperature` — circuit target temperature (`TargetTemperature`).
- `set_dhw_temperature`, `update_mode_temperatures` — honestly report
  "not supported": such commands do not exist in the z3k protocol.
- `update_device_settings` — direct scalar settings write (for advanced use).

### 3. I/O & guard (6)
`set_relay`, `set_io_port_value`, `send_custom_command`, `get_custom_controls`,
`get_guard_zones`, `set_guard_zone`.

### 4. History & events (6)
`get_temperature_history`, `get_heating_circuit_history`,
`get_radio_sensor_history`, `get_boiler_history`, `get_events`,
`get_web_element_history` — time series and the event journal. The Delta-time Array
format is decoded correctly (segments with absolute timestamps, negative deltas;
a single decoder is used by every tool since 1.3.2).

### 5. Analytics (3)
`get_system_summary`, `diagnose_heating`, `get_energy_analysis`.

### 6. Configuration (6) — reworked in 1.3.1
- `get_config` — read the z3k configuration, whole or by section.
- `update_heating_circuit_settings` — circuits: supply setpoint limits,
  hysteresis, burner delays and other fields.
- `update_heating_mode_settings` — mode parameters.
- `update_sensor_settings` — thresholds, notifications, sensor calibration.
- `update_weather_curve` — weather compensation curve (section `pzas`): maps
  outdoor temperature to supply setpoint; axes are encoded as
  `round(10×t + 2730)`, the tool converts °C itself and binds the curve to the
  circuit via the `pza` field.
- `set_device_name` — device name and note.

Section-writing tools use `save_z3k_config` (the whole configuration in one body —
the mechanism of the official web application, established by reverse analysis on
2026-10-25) and **verify the change by re-reading the configuration**, returning
field values before and after: the server answers "ok" to any body, so a re-read
is the only real confirmation.

### 7. Commands & archives (6) — new in 1.3.0
- `set_temporary_heating_mode` — temporary mode for a limited time
  (`SelectHeatingModeTemporary`, args `duration` and optional `hour`/`minute`);
  the previous mode returns automatically when it expires.
- `reset_temporary_heating_mode` — cancel a temporary mode early.
- `run_scenario` — run a scenario configured in the web cabinet.
- `change_web_element` — toggle a custom web control
  (`ChangeWebElementState`, args `state`, `value`).
- `generate_data_archive` — create a data archive for a period.
- `download_data_archive` — download the archive into `zont_archives/`.

## The full z3k command dictionary (25) and support status

| Command | Arguments | Status in ZontMCP |
|---|---|---|
| `TargetTemperature` | `{"value": t}` per circuit | ✅ tool |
| `SelectHeatingMode` | `{"state": 1}`, object_id = mode | ✅ tool |
| `SelectHeatingModeForCircuit` | `{"mode_id": id}` per circuit | ✅ tool |
| `SelectHeatingModeTemporary` | `{"duration": min, hour, minute}` | ✅ tool |
| `ResetHeatingModeTemporary` | `null` | ✅ tool |
| `RunScenario` | `null`, object_id = scenario | ✅ tool |
| `ChangeWebElementState` | `{"state": n, "value": v}` | ✅ tool |
| `ZoneOnGuard` | `{"onguard": bool}` | ✅ (`set_guard_zone`) |
| `ExternalPanel` | `{"shouldAllow": bool}` | not exposed (rarely needed) |
| `RestartDevice` | — | ❌ dangerous: controller reboot |
| `RemoveObject` | — | ❌ dangerous: deletes a config object |
| `ClearRadioModule` | — | ❌ dangerous: wipes radio-sensor pairings |
| `DialUser` | — | ❌ dangerous: call from the SIM card |
| `SendSMSToUser` | — | ❌ dangerous: SMS from the SIM card |
| `AddFob`, `AddRadiosensors`, `AllowFobButtonsAdd`, `AllowSensors433Add`, `AllowTMKeysAdd` | — | ❌ dangerous: radio-equipment pairing mode |
| `SetTestPumpOrRelay`, `SetTestTap` | — | ❌ service tests |
| `StartStopCalibration` | — | ❌ service calibration |
| `ChangeAnalogOutputValue` | — | ❌ equipment actuation |
| `LoadA300DiagAvailableParams`, `UpdateA300DiagInterface` | — | ❌ internal (A300 diagnostics) |

The `command_args` key is mandatory in every request (`null` is allowed); request
format: `{"device_id", "command_name", "object_id", "command_args",
"is_guaranteed"}` — all fields at the top level.

## Mechanisms

- **Commands** are delivered by `my.zont.online`; with `is_guaranteed=true` the
  server retries delivery until the device confirms. Execution is visible in the
  event journal (`get_events`, author `API: <login>`).
- **Configuration writes** — two methods, both on the cabinet endpoint. Scalar
  fields (device name, note) — `update_device` with a flat body. Configuration
  sections (circuits, modes, sensors, weather curves) — ONLY `save_z3k_config`:
  the whole config is read, the needed fields are changed, and the config is sent
  back in one piece (`{"device_id", "config": {…}}`); `update_device` silently
  ignores sections (proven by a live test). Application is confirmed by
  `Sync_z3k_config` in the journal and by re-reading the configuration.
- **History** — Delta-time Array format: segments start with an absolute timestamp
  (value ≥ 100 000 000), inside a segment each step is a negative delta
  (−60 = one minute later).
- **Archives** — `generate_archive` (body: `device_id`, `mintime`, `maxtime`,
  `split_by`) and `download_generated_archive` (GET with `archive_id`).
- **Rate limit** — at most one request per second; the client enforces it
  automatically (1.05 s spacing between requests).
- **Caching** — the device list is cached for 30 s (`ZONT_DEVICES_CACHE_TTL`);
  any write invalidates the cache.

## Boundaries

1. **Creating new configuration objects** (a new circuit, mode or sensor) is not
   verified through the API and not guaranteed — use the web cabinet. Editing
   existing objects works.
2. **Dangerous commands** are deliberately excluded (table above).
3. **The local protocol** (register commands `#S…` over USB) is outside the cloud
   and not supported.
4. **DHW** — no hot-water temperature command exists in the z3k protocol (change it
   in the cabinet or on the boiler panel).
5. The server accepts any `command_name` and any `update_device` body with an "ok"
   response — therefore every tool builds its verification on re-reading state.

## Legacy thermostats (ZONT H-1 / H-1V and similar, non-z3k)

Previous-generation thermostats (`device_type` T100, `widget_type: "zth"`) have no
`z3k_config`: settings and state live directly in device fields. `get_devices`
reports each device's `platform` (`z3k` / `legacy_thermostat`).

- **Read support** — `get_device_state`, `get_system_summary`, `diagnose_heating`,
  `get_boiler_errors`, `get_sensors`, `get_heating_circuits`, `get_boiler_history`,
  `get_temperature_history`, `get_energy_analysis` read the legacy fields:
  OpenTherm telemetry from `io["last-boiler-state"].ot` (flow, setpoint,
  modulation, pressure, status flags), `thermometers` + `rf_status`, thermostat
  modes, hysteresis, boiler delays. History uses the `thermostat_work` and
  `temperature` data types (`z3k_*` types return nothing for these devices).
- **Diagnostics** — boiler fail/power flags, stale boiler state, low/high pressure,
  dead sensors (with days since the last radio packet), control-sensor deviation,
  and "boiler runs continuously but the room stays below target".
- **Writes are blocked** — `send_z3k_command` and `save_z3k_config` refuse
  legacy devices client-side (`UnsupportedDeviceError`, nothing is sent), because
  the server would answer "ok" to a z3k body the device ignores. Change legacy
  thermostat settings in the web cabinet.

## Verified against

Live verification on a BAXI Connect+ controller: command delivery and
execution, configuration writes with re-read confirmation, weather-curve writes,
temporary mode with auto-revert, archive generation/download, history decoding on
real wire data (2026-10-25 … 2026-11-05).

Legacy-thermostat read support verified on a live ZONT H-1V (firmware 158/154)
with a Protherm boiler over OpenTherm (2026-12-04).
