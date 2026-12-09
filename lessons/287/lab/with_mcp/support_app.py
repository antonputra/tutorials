"""The support team's app, with MCP. It needs the package mcp (see requirements.txt).

    python with_mcp/support_app.py "Dana Whitfield (dana.whitfield@example.com) says she was charged twice." -- python3 by_hand/server.py
    TOKEN=support-app-token python with_mcp/support_app.py "..." http://127.0.0.1:8800/mcp

The same app as direct/support_app.py, and it still talks to its model in the format of OpenAI's Responses API.
What is gone: its copy of the tool descriptions, and its code that calls the support API.
It asks the MCP server which tools there are, and it hands every call to the server.
"""
import asyncio
import json
import os
import sys
import urllib.request

import mcp_types
from mcp import Client, StdioServerParameters

MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "mimo-v2.6:9b-q4_K_M")
# NO_REFUND_RULE=1 leaves the rule about refunds out, to see what the model does without it.
REFUND_RULE = "" if os.environ.get("NO_REFUND_RULE") else "Pay an order back only when the buyer was charged twice. "
RULES = ("You work for the support team of a ticket seller. Use the tools to look things up and to act. "
         + REFUND_RULE + "Amounts are in cents. Answer in two or three short sentences.")


def ask_model(items: list, tools: list) -> dict:
    body = {"model": MODEL, "instructions": RULES, "input": items, "tools": tools}
    request = urllib.request.Request(MODEL_URL + "/v1/responses", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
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


async def ask_the_person(context, params) -> mcp_types.ElicitResult:
    """The server has a question for a person. The app shows it and returns the answer; the model is not asked."""
    says = os.environ.get("PERSON_SAYS") or input(f"  ? {params.message} (yes/no) ")
    print(f"  ? the server asks a person: {params.message}")
    print(f"    the person says: {says}")
    return mcp_types.ElicitResult(action="accept", content={"approve": says.strip().lower() == "yes"})


async def main():
    args = sys.argv[1:]
    question, target = (args[0], args[args.index("--") + 1:]) if "--" in args else (args[0], args[1:])
    async with Client(the_server(target), elicitation_callback=ask_the_person) as server:
        listed = await server.list_tools()
        # The server's descriptions, put into the format this app's model wants. Three fields, moved over.
        tools = [{"type": "function", "name": t.name, "description": t.description, "parameters": t.input_schema}
                 for t in listed.tools]
        print(f"→ server tools/list: {', '.join(t.name for t in listed.tools)}")
        items = [{"role": "user", "content": question}]
        for _ in range(8):
            print(f"→ model  POST /v1/responses: {len(tools)} tool descriptions and {len(items)} items")
            answer = ask_model(items, tools)
            calls = [item for item in answer["output"] if item["type"] == "function_call"]
            if not calls:
                print("← model  " + " ".join(part["text"] for item in answer["output"] if item["type"] == "message"
                                             for part in item["content"] if part["type"] == "output_text"))
                return
            for call in calls:
                print(f"← model  {call['name']} {call['arguments']}")
                print(f"  → server tools/call {call['name']}")
                result = await server.call_tool(call["name"], json.loads(call["arguments"]))
                text = " ".join(block.text for block in result.content if block.type == "text")
                print(f"  ← server {'FAILED: ' if result.is_error else ''}{text[:150]}")
                items += [call, {"type": "function_call_output", "call_id": call["call_id"], "output": text}]
        print("the app stopped after 8 requests")


if __name__ == "__main__":
    asyncio.run(main())
