#!/usr/bin/env python3
"""
zont-mcp example: talk to the ZONT API directly from Python (no MCP client).

Prints a compact heating summary: sensors, circuits and boiler telemetry.
This is the same client class the MCP server itself uses.

Usage:
    export ZONT_CLIENT_EMAIL=your@email.com   # Windows: set / $env:
    export ZONT_TOKEN=your_token
    python check_heating.py [device_id]
"""

import sys

# When zont-mcp is installed (pip install zont-mcp / pip install -e .):
from zont_client import ZontClient


def main() -> int:
    client = ZontClient.from_env()

    data = client.get_devices(load_io=True)
    devices = data.get("devices", [])
    if not devices:
        print("No devices found in this account.")
        return 1

    # Pick the requested device or the first one.
    wanted = int(sys.argv[1]) if len(sys.argv) > 1 else None
    device = next((d for d in devices if d.get("id") == wanted), devices[0])

    print(f"Device: {device.get('name')} (id {device.get('id')})")
    print(f"Firmware: {device.get('firmware_version')}")

    cfg = device.get("z3k_config", {})
    state = device.get("io", {}).get("z3k-state", {})

    print("\nSensors:")
    for s in cfg.get("wired_temperature_sensors", []):
        st = state.get(str(s.get("id")), {})
        print(f"  {s.get('name')}: {st.get('curr_temp')} °C")

    for s in cfg.get("radiosensors", []):
        st = state.get(str(s.get("id")), {})
        print(f"  {s.get('name')} (radio): {st.get('temperature')} °C, "
              f"battery {st.get('battery')} V, ok={st.get('sensor_ok')}")

    print("\nCircuits:")
    mode_names = {m.get("id"): m.get("name") for m in cfg.get("heating_modes", [])}
    for c in cfg.get("heating_circuits", []):
        st = state.get(str(c.get("id")), {})
        print(f"  {c.get('name')}: mode {mode_names.get(st.get('mode_id'))}, "
              f"target {st.get('target_temp')} °C, setpoint {st.get('setpoint_temp')} °C")

    print("\nBoiler:")
    for adapter in cfg.get("boiler_adapters", []) or []:
        st = state.get(str(adapter.get("id")), {})
        ot = st.get("ot", {})
        faults = sorted(k for k, v in (st.get("status") or {}).items() if v)
        print(f"  {adapter.get('name')} ({adapter.get('boiler_model')}): "
              f"flow {ot.get('bt')} °C, setpoint {ot.get('cs')} °C, "
              f"modulation {ot.get('rml')} %")
        print(f"  flags: {ot.get('s')}, faults: {faults or 'none'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
