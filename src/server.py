r"""
ZONT MCP Server
===============
MCP server for controlling the ZONT heating system via AI assistants.
MCP-сервер для управления системой отопления ZONT через ИИ.

Transport:      stdio (standard for local MCP servers)
Authentication: ZONT auth token via environment variables

Environment variables:
    ZONT_CLIENT_EMAIL — account email address (required)
    ZONT_TOKEN        — auth token (preferred; avoids login on each run)
    ZONT_LOGIN        — login (used only for initial token retrieval)
    ZONT_PASSWORD     — password (used only for initial token retrieval)

Claude Desktop configuration (add to claude_desktop_config.json):
    {
        "mcpServers": {
            "zont": {
                "command": "/path/to/.venv/bin/python",
                "args": ["/path/to/zont-mcp/src/server.py"],
                "env": {
                    "ZONT_CLIENT_EMAIL": "your@email.com",
                    "ZONT_TOKEN": "your_token"
                }
            }
        }
    }

Windows note: Claude Desktop installed from the Microsoft Store (MSIX) reads its
config from a virtualised path, NOT from %APPDATA%\Claude\:
    %LOCALAPPDATA%/Packages/Claude_pzs8sxrjxfjjc/LocalCache/Roaming/Claude/claude_desktop_config.json
"""

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (one level above src/)
load_dotenv(Path(__file__).parent.parent / ".env")

# Add src/ to sys.path so tool modules can import zont_client without a package install
sys.path.insert(0, os.path.dirname(__file__))

from mcp.server.fastmcp import FastMCP

from tools import analytics, commands, config, control, devices, heating, history
from zont_client import ZontAPIError, ZontClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("zont-mcp")


def create_server() -> FastMCP:
    """
    Initialise and configure the MCP server.

    Creates the FastMCP instance, authenticates the ZONT client, and registers
    all tool groups. Exits with status 1 if authentication fails.
    """
    mcp = FastMCP(
        name="zont-mcp",
        instructions=(
            "MCP server for controlling the ZONT heating system via AI. "
            "Supports all ZONT devices: BAXI Connect+, H-2000+, SMART NEW, Climatic, etc. "
            "Tools: state reading, heating control, history, guard zones, diagnostics."
        ),
    )

    # Initialise the API client from environment variables
    try:
        client = ZontClient.from_env()
    except ZontAPIError as e:
        logger.error("Failed to initialise ZONT client: %s", e)
        sys.exit(1)

    # Obtain token via login/password if no token is configured
    if not client.token:
        if client.login and client.password:
            logger.info("No token set, requesting via get_authtoken...")
            try:
                token = client.get_authtoken()
                logger.info("Token obtained successfully.")
                # Print to stderr so the user can persist it in ZONT_TOKEN
                print(
                    f"[ZONT MCP] Token obtained: {token}\n"
                    f"Save it to ZONT_TOKEN to avoid re-authenticating on each start.",
                    file=sys.stderr,
                )
            except ZontAPIError as e:
                logger.error("Failed to obtain token: %s", e)
                sys.exit(1)
        else:
            logger.error(
                "Neither ZONT_TOKEN nor ZONT_LOGIN+ZONT_PASSWORD are set."
            )
            sys.exit(1)

    # Register tool groups. Each module's register() function attaches its
    # @mcp.tool() decorated functions to the FastMCP instance.
    devices.register(mcp, client)   # Group 1: device state
    heating.register(mcp, client)   # Group 2: heating control
    control.register(mcp, client)   # Group 3: I/O and guard zones
    history.register(mcp, client)   # Group 4: history and events
    analytics.register(mcp, client) # Group 5: analytics and diagnostics
    config.register(mcp, client)    # Group 6: configuration read/write
    commands.register(mcp, client)  # Group 7: extra commands and archives

    logger.info("ZONT MCP server started. Client: %s.", client.client_email)
    return mcp


def main():
    """Entry point. Creates the server and runs it over stdio transport."""
    mcp = create_server()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
