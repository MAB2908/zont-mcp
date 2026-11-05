# Example: full diagnostic session via an MCP client

**[Русская версия](README.ru.md)**

A ready-made conversation that finds typical heating problems. Works in any
MCP-connected assistant (Claude Desktop, Cursor, VS Code, …) once zont-mcp is
configured — see [docs/setup.md](../../docs/setup.md).

## Steps

1. Connect zont-mcp to your client ([docs/setup.md](../../docs/setup.md)).
2. Paste the prompt below.
3. Read the answer; the "what to expect" section below explains the tool calls.

## The prompt

```
Run a full diagnosis of my heating system: check the boiler for errors, all
sensors, water pressure and whether the heating mode is active. Then explain
what is fine and what needs attention.
```

## What happens under the hood

| Step | Tool called | What you get |
|------|-------------|--------------|
| 1 | `diagnose_heating` | One call returning known failure signatures: boiler-bus connection, mode reset after a controller reboot, low water pressure, dead radio sensors, guard alarms |
| 2 | `get_boiler_errors` | Active fault flags of the boiler adapter + live telemetry (flow temp, setpoint, modulation, burner flags) |
| 3 | `get_events` | Recent journal: mode changes, faults, connectivity drops |
| 4 | `get_sensors` | Every sensor with current readings (optional, if diagnosis flagged sensors) |

## Typical findings and fixes

- *"Circuit has no active mode — lost after controller reboot"* → ask:
  `Enable mode "Comfort" in all circuits.` (`set_heating_mode_all`)
- *"Boiler connection lost (no_boiler_connection)"* → physical: check the bus
  cable between controller and boiler.
- *"Pressure low: 0.7 bar"* → repressurise the system to 1.5–2.0 bar.
- *"Radio sensor not responding"* → check the sensor battery.

## Variations

- Short version: `Check the boiler status.` → `get_boiler_errors` only.
- History version: `Was everything OK during the last week?` → `get_events`
  + `get_energy_analysis` (7 days).
