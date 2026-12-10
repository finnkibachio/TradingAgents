"""
Start the gs-quant MCP server TradingAgents connects to:  python -m gsq_bridge [--host H] [--port P]

The time-series analytics in gsq_bridge.tools are always served. gs-quant's own Marquee tools (datasets,
security master, Marketview) are added when Marquee OAuth credentials are in the environment or a .env
file (CLIENT_ID and CLIENT_SECRET); without them the server still starts, which gs-quant's own launcher
(python -m gs_quant.mcp server) does not.
"""

import argparse
import os

from dotenv import find_dotenv, load_dotenv
from fastmcp import FastMCP

from gs_quant.mcp import McpServiceConfig, run_mcp_server
from gs_quant.mcp.tools import discover_tools, get_registered_tools


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m gsq_bridge", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="address to bind (default: this machine only)")
    parser.add_argument("--port", type=int, default=4301)
    parser.add_argument("--base-path", default="/mcp")
    parser.add_argument("--environment", default=None, help="Marquee environment (default Prod)")
    args = parser.parse_args()

    load_dotenv(find_dotenv(usecwd=True))
    client_id, client_secret = os.environ.get("CLIENT_ID"), os.environ.get("CLIENT_SECRET")

    mcp = FastMCP("GsQuantBridge")
    discover_tools("gsq_bridge.tools")
    marquee = bool(client_id and client_secret)
    if marquee:
        from gs_quant.mcp.middleware import LocalUserAuthMiddleware

        discover_tools("gs_quant.mcp.tools")
        mcp.add_middleware(LocalUserAuthMiddleware(args.environment, client_id=client_id, client_secret=client_secret))
    tools = get_registered_tools()
    for tool in tools.values():
        mcp.add_tool(tool)

    print(f"gs-quant bridge: {len(tools)} tools at http://{args.host}:{args.port}{args.base_path}")
    print(
        "Marquee tools: on (CLIENT_ID is set)"
        if marquee
        else "Marquee tools: off (set CLIENT_ID and CLIENT_SECRET to add datasets and the security master)"
    )
    config = McpServiceConfig()
    config.host, config.port, config.base_path = args.host, args.port, args.base_path
    run_mcp_server(mcp, config, port=args.port)


if __name__ == "__main__":
    main()
