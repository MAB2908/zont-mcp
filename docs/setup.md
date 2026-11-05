# Installation and configuration guide

**[По-русски](setup.ru.md)**

Details behind the [README](../README.md) quick start: obtaining a token, every
variable, ready-to-use snippets for each MCP client, and troubleshooting.

## Requirements

- Python 3.11 or newer
- A ZONT account (zont-online.ru) with a registered device
- Any MCP-compatible client (Claude Desktop, Claude Code, Cursor, VS Code, ZCode, …)

## Install

From PyPI (Python Package Index):

```bash
pip install zont-mcp
```

From source:

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp
python -m venv .venv
source .venv/bin/activate        # Linux / macOS; Windows: .venv\Scripts\activate
pip install -e .
```

Both ways install the `zont-mcp` console command; `python src/server.py` is
equivalent when running from a source checkout.

## Environment variables

Credentials come **only** from environment variables or a `.env` file in the
project root (template: `.env.example`, git-ignored — never committed).

| Variable | Meaning |
|----------|---------|
| `ZONT_CLIENT_EMAIL` | ZONT account email — **required** |
| `ZONT_TOKEN` | permanent API token — preferred |
| `ZONT_LOGIN` / `ZONT_PASSWORD` | only for one-time token retrieval |
| `ZONT_DEVICES_CACHE_TTL` | optional: device-list cache, seconds (default 30) |

```env
ZONT_CLIENT_EMAIL=your@email.com
ZONT_TOKEN=
ZONT_LOGIN=
ZONT_PASSWORD=
```

**Obtaining the token:**

1. Set `ZONT_LOGIN` and `ZONT_PASSWORD`, leave `ZONT_TOKEN` empty.
2. Run the server once — the token is printed to stderr.
3. Copy it into `ZONT_TOKEN`; the login and password can then be removed.

The token can be revoked at any time in the ZONT web cabinet.

## Connecting an MCP client

Every client needs the same three things: the launch command and the
`ZONT_CLIENT_EMAIL` + `ZONT_TOKEN` variables. `<PATH>` below is your clone folder.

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
give it the interpreter path and the script path as in the examples above; if it
supports an `env` field, pass the two variables there. With the package installed
(`pip install zont-mcp` or `pip install -e .`) you may point the command straight
at the `zont-mcp` entry point — in that case the `.env` file in the project root
is picked up automatically.

## Verifying

Ask your assistant:

```
Show the list of my ZONT devices.
```

If credentials are missing or invalid the server exits immediately with an
explanation in stderr; MCP clients show that output in their server logs.

## Known limitations

- OpenTherm telemetry requires a digital bus adapter physically connected to the
  boiler and configured in the ZONT web cabinet; the parameter set depends on the
  boiler model.
- DHW temperature control does not exist in the current z3k command protocol —
  the corresponding tool reports this honestly instead of sending a fake command.
- History depth is limited by the ZONT subscription plan (free tier — 3 months).
- Creating new configuration objects (a new circuit, mode or sensor) is not
  supported — use the web cabinet; editing existing objects works.

Full capability boundaries: [CAPABILITIES.md](../CAPABILITIES.md).
