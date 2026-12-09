"""The fraud team's agent, with MCP. It needs the package mcp (see requirements.txt).

    python with_mcp/fraud_agent.py "Check leo.fischer@example.com." -- python3 by_hand/server.py
    TOKEN=support-app-token python with_mcp/fraud_agent.py "..." http://127.0.0.1:8800/mcp

The same agent as direct/fraud_agent.py, and it still talks to its model in the format of Anthropic's Messages API.
What is gone: its copy of the tool descriptions, and its code that calls the support API.
"""
import asyncio
import json
import os
import sys
import urllib.request

from mcp import Client, StdioServerParameters

MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "mimo-v2.6:9b-q4_K_M")
RULES = ("You are the fraud team's agent at a ticket seller. When a buyer has two paid orders for the same event "
         "less than two minutes apart, the second one is a double charge: pay it back in full. Amounts are in cents. "
         "Then report what you did in two short sentences.")


def ask_model(messages: list, tools: list) -> dict:
    body = {"model": MODEL, "max_tokens": 2048, "system": RULES, "messages": messages, "tools": tools}
    request = urllib.request.Request(MODEL_URL + "/v1/messages", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-api-key": "local",
                                              "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(request, timeout=600) as reply:
        return json.load(reply)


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
        # The server's descriptions, put into the format this agent's model wants. Three fields, moved over.
        tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in listed.tools]
        print(f"→ server tools/list: {', '.join(t.name for t in listed.tools)}")
        messages = [{"role": "user", "content": question}]
        for _ in range(8):
            print(f"→ model  POST /v1/messages: {len(tools)} tool descriptions and {len(messages)} messages")
            answer = ask_model(messages, tools)
            calls = [block for block in answer["content"] if block["type"] == "tool_use"]
            if not calls:
                print("← model  " + " ".join(block["text"] for block in answer["content"] if block["type"] == "text"))
                return
            results = []
            for call in calls:
                print(f"← model  {call['name']} {json.dumps(call['input'])}")
                print(f"  → server tools/call {call['name']}")
                result = await server.call_tool(call["name"], call["input"])
                text = " ".join(block.text for block in result.content if block.type == "text")
                print(f"  ← server {'FAILED: ' if result.is_error else ''}{text[:150]}")
                results.append({"type": "tool_result", "tool_use_id": call["id"], "content": text, "is_error": result.is_error})
            messages += [{"role": "assistant", "content": answer["content"]}, {"role": "user", "content": results}]
        print("the agent stopped after 8 requests")


if __name__ == "__main__":
    asyncio.run(main())
