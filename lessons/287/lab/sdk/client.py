"""The official SDK's client, in a few lines. It needs the package mcp (see requirements.txt).

    python sdk/client.py [--mode auto|legacy] [--refund] -- python3 by_hand/server.py
    python sdk/client.py [--mode auto|legacy] [--refund] [--token TOKEN] http://127.0.0.1:8800/mcp

It connects to a server (it starts a local one, or it calls one over HTTP), asks what the server is
and which tools it has, and finds a buyer's orders. With --refund it also pays one order back.

--mode auto is the SDK's default: it asks server/discover first, and opens the older way if the server cannot answer.
"""
import asyncio
import json
import sys

from mcp import Client, StdioServerParameters
from mcp.shared.exceptions import MCPError


def short(result) -> str:
    """A tool's answer on one line: its text, and whether the tool said it failed."""
    text = " ".join(block.text for block in result.content if block.type == "text")
    return ("FAILED: " if result.is_error else "") + text


async def run():
    sys.stdout.reconfigure(line_buffering=True)  # each line at once, so it lands in order beside a tap's
    args = sys.argv[1:]
    options, target = (args[:args.index("--")], args[args.index("--") + 1:]) if "--" in args else (args[:-1], args[-1:])
    mode = options[options.index("--mode") + 1] if "--mode" in options else "auto"
    if target[0].startswith("http"):
        server = target[0]
        if "--token" in options:
            import httpx2
            from mcp.client.streamable_http import streamable_http_client
            headers = {"Authorization": "Bearer " + options[options.index("--token") + 1]}
            server = streamable_http_client(target[0], http_client=httpx2.AsyncClient(headers=headers))
    else:
        server = StdioServerParameters(command=target[0], args=target[1:])

    async with Client(server, mode=mode) as client:
        print(f"connected: revision {client.protocol_version}, server {client.server_info.name} {client.server_info.version}")
        listed = await client.list_tools()
        for tool in listed.tools:
            print(f"tool: {tool.name}({', '.join(tool.input_schema['properties'])})")
        found = await client.call_tool("find_orders", {"email": "dana.whitfield@example.com"})
        orders = json.loads(found.content[0].text)["orders"]
        for order in orders:
            print(f"order {order['id']}: {order['event']}, seat {order['seat']}, {order['status']}, {order['amount_cents']} cents")
        if "--refund" in options:
            refund = {"order_id": orders[-1]["id"], "amount_cents": orders[-1]["amount_cents"], "reason": "charged twice"}
            print("refund:", short(await client.call_tool("refund_order", refund)))
            print("refund again:", short(await client.call_tool("refund_order", refund)))


def refusals(error: BaseException) -> list[MCPError]:
    """The protocol errors inside whatever the SDK raised (it wraps them in groups)."""
    if isinstance(error, MCPError):
        return [error]
    return [found for inner in getattr(error, "exceptions", []) for found in refusals(inner)]


def main():
    try:
        asyncio.run(run())
    except BaseException as error:
        refused = refusals(error)
        if not refused:
            raise
        for one in refused:
            print(f"the server refused: {one.error.code} {one.error.message}")
        sys.exit(1)


if __name__ == "__main__":
    main()
