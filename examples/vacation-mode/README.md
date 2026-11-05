# Example: "leaving for a week" scenario

**[Русская версия](README.ru.md)**

Switch the whole system to an economy mode before a trip and back after —
with verification. Works in any MCP-connected assistant once zont-mcp is
configured — see [docs/setup.md](../../docs/setup.md).

## Steps

1. Connect zont-mcp to your client.
2. Paste the "leaving" prompt below.
3. After returning, paste the "back home" prompt.

## Leaving

```
I'm leaving for a week. Show me the available heating modes, switch the whole
system to the most economical one that still protects the house from freezing,
then verify the change and make sure there are no boiler errors.
```

What the assistant does:

| Step | Tool | Result |
|------|------|--------|
| 1 | `get_heating_circuits` | Lists every circuit with its available modes and target temperatures |
| 2 | `set_heating_mode_all` | Selects the economy/antifreeze mode everywhere (guaranteed delivery) |
| 3 | `get_device_state` | Verifies the active mode and target temperature |
| 4 | `diagnose_heating` | Confirms no faults before you leave |

Temporary alternative (auto-revert): `Switch to economy mode for 7 days`
→ `set_temporary_heating_mode` with `duration_minutes=10080`; the previous
mode returns automatically.

## Back home

```
I'm back. Return the heating to comfort mode everywhere and check that the
house warms up normally.
```

The assistant calls `set_heating_mode_all` (comfort mode), verifies with
`get_device_state` and can watch the temperature with `get_temperature_history`
an hour later.

## Notes

- A circuit is turned on/off only by switching its mode — there is no separate
  "off" command.
- Mode names and ids are account-specific; the assistant always discovers them
  via `get_heating_circuits` first.
