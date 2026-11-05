# zont-mcp

**MCP server for controlling ZONT heating systems with AI assistants**

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-compatible-green.svg)](https://modelcontextprotocol.io)

**[README на русском](README.ru.md)**

---

## What this is

A local [MCP](https://modelcontextprotocol.io) (Model Context Protocol) server that connects
AI assistants — Claude Desktop, Claude Code, Cursor, VS Code, ZCode and any other
MCP-compatible client — to the ZONT cloud service through the official REST API.

Once connected, the AI can read the state of your heating system, control it, analyse
history and diagnose problems — all in natural language.

Supported devices: **BAXI Connect+**, ZONT H-2000+, SMART NEW, H-1V, Climatic
and every model compatible with the ZONT API.

```
┌─────────────┐   MCP (stdio)   ┌──────────┐   HTTPS    ┌─────────────────┐
│ AI assistant │ ◄──────────────► │ zont-mcp │ ─────────► │  ZONT cloud API │
└─────────────┘                  └──────────┘            └────────┬────────┘
                                                                     │
                                                            ┌────────▼────────┐
                                                            │  ZONT controller │
                                                            │  + boiler (bus)  │
                                                            └─────────────────┘
```

The server runs locally on your machine, opens no network ports and talks to exactly
two ZONT endpoints over HTTPS:

- `https://my.zont.online/api` — reading state, sending commands, history, archives;
- `https://lk.zont-online.ru/api` — writing device configuration (the same endpoint
  the official web cabinet uses).

## Features — 38 tools in 7 groups

| Group | Tools |
|-------|-------|
| **Devices & state** | Device list, full current state (incl. boiler adapter telemetry), heating circuits with modes, boiler faults, all sensors |
| **Heating control** | Select mode per circuit or everywhere, target temperature, temporary modes with auto-revert, device settings |
| **I/O & security** | Relays, arbitrary I/O ports, custom commands, custom web controls, guard zones |
| **History & events** | Sensor temperatures, circuits, radio sensors, **boiler OpenTherm telemetry**, event journal, web-element history |
| **Analytics** | Full system snapshot, automated diagnostics with recommendations, period analysis |
| **Configuration** | **Read/write device settings: circuits, modes, sensors, weather compensation curve** (web-cabinet level, with automatic backup and write verification) |
| **Commands & archives** | Temporary heating modes, scenarios, web controls, data archive generation and download |

Full details: [CAPABILITIES.md](CAPABILITIES.md) · tool-by-tool reference:
[references/tools-reference.md](references/tools-reference.md) · working rules for AI agents:
[AGENTS.md](AGENTS.md) · secret handling: [SECURITY.md](SECURITY.md)

### Boiler OpenTherm telemetry

With a digital bus adapter connected, `get_boiler_history` returns historical boiler
telemetry series:

| Key | Meaning |
|-----|---------|
| `bt` | actual boiler water temperature, °C |
| `cs` | calculated supply temperature — boiler setpoint, °C |
| `rml` | burner modulation level, % |
| `ds` | DHW (domestic hot water) design temperature, °C |
| `s`  | burner status flags: `ch` heating, `dhw` hot water, `fl` flame on |
| `rwt`, `ot`, `dt`, `wp`, `fr` | return temperature, outdoor temp, DHW actual, water pressure, DHW flow — when the boiler model transmits them |

### Built-in safety

- Dangerous firmware commands (device restart, object deletion, SMS/calls from the
  SIM card, radio-equipment pairing, service tests) are deliberately **not exposed**.
- Every configuration write first saves a local backup of the previous config, then
  verifies the change by re-reading it.
- `get_config` masks device passwords by default (`reveal_secrets` parameter exists
  for local recovery).
- The client automatically respects the API rate limit (1 request per second).

## Requirements

- Python 3.11 or newer
- A ZONT account (zont-online.ru) with a registered device
- Any MCP-compatible client (Claude Desktop, Claude Code, Cursor, VS Code, ZCode, …)

## Installation

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp

python -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows

pip install -e .
```

After `pip install -e .` a `zont-mcp` command appears inside the virtual environment.
The server can then be started either way:

```bash
zont-mcp                          # console entry point
python src/server.py              # direct script — equally fine
```

## Configuration

All credentials live **only** in environment variables (or a local `.env` file —
never committed). Copy the template and fill in your values:

```bash
cp .env.example .env
```

```env
# ZONT account email (required)
ZONT_CLIENT_EMAIL=your@email.com

# Permanent API token (preferred)
ZONT_TOKEN=

# Login/password — only for one-time token retrieval
ZONT_LOGIN=
ZONT_PASSWORD=

# Optional: cache lifetime for the device list, seconds (default 30)
# ZONT_DEVICES_CACHE_TTL=30
```

**How to obtain a token:**

1. Set `ZONT_LOGIN` and `ZONT_PASSWORD`, leave `ZONT_TOKEN` empty.
2. Start the server once — the token is printed to stderr.
3. Copy it into `ZONT_TOKEN`; the login and password can then be removed.

The token can be revoked at any time in the ZONT web cabinet.

## Connecting an MCP client

Every client needs the same three things: the command to launch the server, and the
`ZONT_CLIENT_EMAIL` + `ZONT_TOKEN` environment variables. Below are ready-to-use
snippets (`<PATH>` is the folder you cloned into).

### Claude Desktop — Windows

Config path for the Microsoft Store (MSIX) build — note the virtualised location:

```
%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json
```

```json
{
  "mcpServers": {
    "zont": {
      "command": "C:\\PATH\\zont-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\PATH\\zont-mcp\\src\\server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### Claude Desktop — macOS / Linux

`~/Library/Application Support/Claude/claude_desktop_config.json`
(macOS) or `~/.config/claude/claude_desktop_config.json` (Linux):

```json
{
  "mcpServers": {
    "zont": {
      "command": "/PATH/zont-mcp/.venv/bin/python",
      "args": ["/PATH/zont-mcp/src/server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add zont --env ZONT_CLIENT_EMAIL=your@email.com --env ZONT_TOKEN=your_token -- /PATH/zont-mcp/.venv/bin/python /PATH/zont-mcp/src/server.py
```

### Cursor

`~/.cursor/mcp.json` (or `.cursor/mcp.json` in the project):

```json
{
  "mcpServers": {
    "zont": {
      "command": "/PATH/zont-mcp/.venv/bin/python",
      "args": ["/PATH/zont-mcp/src/server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### VS Code and other stdio clients

The server is a standard stdio MCP server. If your client only asks for a command,
use the interpreter path and the script path as in the examples above; if it
supports an `env` field, pass the two variables there. After `pip install -e .`
you may also point the command straight at the `zont-mcp` entry point
(`.venv/bin/zont-mcp` / `.venv\Scripts\zont-mcp.exe`) — in that case the `.env`
file next to the project root is picked up automatically.

### Verifying it works

Ask your assistant:

```
Show the list of my ZONT devices.
```

If the server is misconfigured, it exits immediately with an explanation in
stderr; MCP clients show that output in their server logs.

## Example prompts

```
Check the boiler and the heating system status.
```
```
Show the boiler water temperature and burner activity for the last hour.
```
```
Set the home temperature to 22 degrees.
```
```
Switch everything to Economy mode — I'm leaving for a week.
```
```
Any boiler errors right now? If yes, what should I do?
```
```
Analyse the heating performance over the last 7 days.
```

More: [examples/prompts.md](examples/prompts.md) (English and Russian).

## Documentation map

| Document | Purpose |
|----------|---------|
| [AGENTS.md](AGENTS.md) | Working rules for AI agents: call order, verification, limitations |
| [CAPABILITIES.md](CAPABILITIES.md) | Everything the server can and cannot do; full z3k command dictionary |
| [references/tools-reference.md](references/tools-reference.md) | All 38 tools with parameters |
| [references/api-methods.md](references/api-methods.md) | Underlying ZONT API methods |
| [CHANGELOG.md](CHANGELOG.md) | Release history (English + Russian) |
| [SECURITY.md](SECURITY.md) | Credential handling, network boundaries |

Russian versions of the main documents: [README.ru.md](README.ru.md),
[AGENTS.ru.md](AGENTS.ru.md), [CAPABILITIES.ru.md](CAPABILITIES.ru.md).

## Relationship to defanator/zont_api

The project [`defanator/zont_api`](https://github.com/defanator/zont_api) — a Python
library for the ZONT API — was studied during development and used as a knowledge
source: the `z3k_boiler_adapter` data format (a dict of named time series) and the
OpenTherm parameter list (`bt`, `cs`, `rml`, `ds`, `s`).

| Aspect | defanator/zont_api | zont-mcp |
|--------|--------------------|----------|
| Purpose | Python library for developers | MCP server for AI assistants |
| Interface | `import zont_api` in code | Natural language via any MCP client |
| Boiler control | No | Yes — modes, temperatures, relays |
| Configuration writes | No | Yes — circuits, modes, sensors, weather curve |
| Radio sensor history | No | Yes |
| Diagnostics & analytics | No | Yes |
| Event journal | No | Yes |
| Prometheus exporter / CSV | Yes | No |
| Tests | pytest, tox, CI | Basic unittest suite |

## Known limitations

- OpenTherm telemetry requires a digital bus adapter physically connected to the
  boiler and configured in the ZONT web cabinet. The parameter set depends on the
  boiler model.
- DHW temperature control is not present in the current z3k command protocol — the
  corresponding tool reports this honestly instead of sending a fake command.
- History depth is limited by the ZONT subscription plan (free tier — 3 months).
- Creating new configuration objects (a new circuit, mode or sensor) is not
  supported — use the web cabinet; editing existing objects works.

## Security

- Credentials are stored only in environment variables / the local `.env` file
  (git-ignored); never in code.
- The server opens no listening ports: it communicates over stdio and outbound
  HTTPS to the two ZONT endpoints only.
- Device passwords are masked in `get_config` responses by default.
- Configuration writes create local backups in `zont_config_backups/` (git-ignored).

Details: [SECURITY.md](SECURITY.md).

## Disclaimer

This is an independent open-source project. It is not affiliated with, endorsed by,
or supported by ZONT or Micro Line (Микро Лайн). "ZONT", "BAXI" and related names
are trademarks of their respective owners. The project uses only the official
public ZONT API.

## License

MIT — see [LICENSE](LICENSE).
