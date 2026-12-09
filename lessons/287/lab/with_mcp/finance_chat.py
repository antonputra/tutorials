"""The finance team's chat app, with MCP. It needs the package mcp (see requirements.txt).

    TOKEN=finance-app-token python with_mcp/finance_chat.py "How much did priya.nair@example.com pay us in total?" http://127.0.0.1:8800/mcp
    python with_mcp/finance_chat.py "How much did priya.nair@example.com pay us in total?" -- python3 by_hand/server.py

The same app as direct/finance_chat.py, and it still talks to its model in Ollama's own format (/api/chat).
What is gone: its own tool descriptions, its code that calls the support API, and the API's key.
It asks the MCP server which tools there are, and it hands every call to the server.
Over HTTP it sends its own access token with every request.
"""
import asyncio
import json
import os
import sys
import urllib.request

from mcp import Client, StdioServerParameters

MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "mimo-v2.6:9b-q4_K_M")
RULES = ("You answer the finance team's questions about ticket orders, and you pay orders back when they ask. "
         "Amounts are in cents; say them in dollars. Answer in one or two short sentences.")


def ask_model(messages: list, tools: list) -> dict:
    body = {"model": MODEL, "stream": False, "messages": messages, "tools": tools}
    request = urllib.request.Request(MODEL_URL + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as reply:
        return json.load(reply).get("message", {})


def the_server(target: list[str]):
    """A URL, or the command that starts a local server."""
    if not target[0].startswith("http"):
        return StdioServerParameters(command=target[0], args=target[1:], env=dict(os.environ))
    if "TOKEN" not in os.environ:
        return target[0]
    import httpx2
    from mcp.client.streamable_http import streamable_http_client
    return streamable_http_client(target[0], http_client=httpx2.AsyncClient(headers={"Authorization": "Bearer " + os.environ["TOKEN"]}))


async def main():
    args = sys.argv[1:]
    question, target = (args[0], args[args.index("--") + 1:]) if "--" in args else (args[0], args[1:])
    async with Client(the_server(target)) as server:
        listed = await server.list_tools()
        # The server's descriptions, put into the format this app's model wants. Three fields, moved over.
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                 for t in listed.tools]
        print(f"→ server tools/list: {', '.join(t.name for t in listed.tools)}")
        messages = [{"role": "system", "content": RULES}, {"role": "user", "content": question}]
        for _ in range(8):
            print(f"→ model  POST /api/chat: {len(tools)} tool descriptions and {len(messages)} messages")
            message = ask_model(messages, tools)
            if not message.get("tool_calls"):
                print("← model  " + (message.get("content") or json.dumps(message)))
                return
            messages.append(message)
            for call in message["tool_calls"]:
                name, arguments = call["function"]["name"], call["function"]["arguments"]
                print(f"← model  {name} {json.dumps(arguments)}")
                print(f"  → server tools/call {name}")
                result = await server.call_tool(name, arguments)
                text = " ".join(block.text for block in result.content if block.type == "text")
                print(f"  ← server {'FAILED: ' if result.is_error else ''}{text[:150]}")
                messages.append({"role": "tool", "tool_name": name, "content": text})
        print("the app stopped after 8 requests")


if __name__ == "__main__":
    asyncio.run(main())
