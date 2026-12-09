"""The same four tools, with the official SDK. It needs the package mcp (see requirements.txt).

    python sdk/server.py                       an app starts it, and they talk on standard input and output
    python sdk/server.py --http 8800           it listens on http://127.0.0.1:8800/mcp, for any app that can reach it
    python sdk/server.py --http 8800 --tokens sdk/tokens.json
                                               the same, and every request must carry  Authorization: Bearer <token>

--read-only leaves out the two tools that change something.
--ask-first makes the server ask a person before it pays an order back, whichever app is calling.
--public-url is the address the callers use, when it is not the address this copy listens on (a load balancer).

tokens.json stands in for the company's sign-in system. It says who holds each token, what the token allows,
and which server the token was made for.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import Elicit, ElicitationResult, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

API = os.environ.get("SUPPORT_API_URL", "http://127.0.0.1:8700")
KEY = os.environ.get("SUPPORT_API_KEY", "lab-key")
COPY = os.environ.get("COPY_NAME", "support-tools")
OVER_HTTP = False
ASK_FIRST = False
SIGN_IN = "http://127.0.0.1:9000"  # where the company's sign-in system would be; nothing listens there in this lab


def api(method: str, path: str, body: dict | None = None) -> dict:
    """One call to the support API, with this server's own key. An answer that is not a yes becomes the tool's error."""
    request = urllib.request.Request(API + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as refused:
        raise ToolError(json.load(refused)["error"])
    except urllib.error.URLError as down:
        raise ToolError(f"the support API did not answer: {down.reason}")


def caller() -> str:
    """Who is calling: the holder of the request's token. With no token, the server cannot know."""
    token = get_access_token()
    return token.client_id if token else "a caller with no token" if OVER_HTTP else "the app that started me"


def note(text: str):
    sys.stderr.write(f"{COPY}: {text}\n")
    sys.stderr.flush()


def find_orders(email: Annotated[str, Field(description="The buyer's email address")]) -> dict:
    """Find every order made with this email address: the event, the seat, the status (paid, failed or refunded),
    the amount in cents, when it was paid, and whether the ticket was sent."""
    note(f"find_orders {email}, asked by {caller()}")
    return api("GET", "/orders?email=" + urllib.parse.quote(email))


def search_help(question: Annotated[str, Field(description="The question, in plain words")]) -> dict:
    """Search the help articles for this question. Returns the three closest articles, each with a score."""
    note(f"search_help, asked by {caller()}")
    return api("GET", "/help/search?q=" + urllib.parse.quote(question))


def resend_ticket(order_id: Annotated[int, Field(description="The order's number")]) -> dict:
    """Send the ticket of a paid order again, to the email address on the order."""
    note(f"resend_ticket {order_id}, asked by {caller()}")
    return api("POST", f"/orders/{order_id}/resend-ticket", {})


class Approval(BaseModel):
    approve: bool = Field(description="Pay this order back?")


def may_refund() -> bool:
    token = get_access_token()
    return not token or "orders:refund" in token.scopes


def ask_a_person(order_id: int, amount_cents: int, reason: str) -> Elicit[Approval] | Approval:
    """With --ask-first, a refund waits for a person's answer. The app shows the question. The model does not answer it."""
    if not ASK_FIRST or not may_refund():
        return Approval(approve=True)
    return Elicit(f"Pay back ${amount_cents / 100:.2f} for order {order_id}? The reason given: {reason}", Approval)


def refund_order(order_id: Annotated[int, Field(description="The order's number")],
                 amount_cents: Annotated[int, Field(description="How much to pay back, in cents")],
                 reason: Annotated[str, Field(description="Why the order is paid back")],
                 answer: Annotated[ElicitationResult[Approval], Resolve(ask_a_person)]) -> dict:
    """Pay back an order to the buyer's card. Give the order's number, the amount in cents and the reason."""
    if not may_refund():
        note(f"refund_order {order_id} REFUSED: {caller()}'s token does not allow refunds")
        raise ToolError("This app's token allows reading orders, not paying them back.")
    if answer.action != "accept" or not answer.data.approve:
        note(f"refund_order {order_id} STOPPED: a person said no")
        raise ToolError("A person looked at this refund and said no.")
    note(f"refund_order {order_id}, {amount_cents} cents, asked by {caller()}")
    return api("POST", f"/orders/{order_id}/refund", {"amount_cents": amount_cents, "reason": reason})


def refund_policy() -> str:
    """The company's refund policy, as the support team reads it."""
    return (Path(__file__).parent / "refund-policy.md").read_text()


def charged_twice(email: Annotated[str, Field(description="The buyer's email address")]) -> str:
    """A buyer says they were charged twice for one event."""
    return (f"The buyer {email} says they were charged twice. Find their orders. If two paid orders are for the same "
            "event, tell me which one is the second and how much it was. Do not pay anything back before I say yes.")


class Tokens:
    """Checks a token against tokens.json. A real server asks the company's sign-in system, or checks a signature."""

    def __init__(self, path: str):
        self.known = json.loads(Path(path).read_text())["tokens"]

    async def verify_token(self, token: str) -> AccessToken | None:
        entry = self.known.get(token)
        if entry is None:
            return None
        return AccessToken(token=token, client_id=entry["who"], scopes=entry["allows"], resource=entry["made_for"])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--http", type=int, metavar="PORT")
    parser.add_argument("--tokens", metavar="FILE")
    parser.add_argument("--public-url")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--ask-first", action="store_true")
    args = parser.parse_args()
    global OVER_HTTP, ASK_FIRST
    OVER_HTTP, ASK_FIRST = bool(args.http), args.ask_first

    settings = {}
    if args.tokens:
        public = args.public_url or f"http://127.0.0.1:{args.http}/mcp"
        settings = {"token_verifier": Tokens(args.tokens),
                    "auth": AuthSettings(issuer_url=SIGN_IN, resource_server_url=public, validate_token_resource=True)}
    server = MCPServer("support-tools", version="0.2.0", **settings,
                       instructions="Tools for the support team of a ticket seller: orders, tickets, refunds, help articles.")
    for tool in [find_orders, search_help] + ([] if args.read_only else [resend_ticket, refund_order]):
        server.tool()(tool)
    server.resource("support://refund-policy", mime_type="text/markdown")(refund_policy)
    server.prompt()(charged_twice)

    if args.http:
        note(f"listening on http://127.0.0.1:{args.http}/mcp" + (", a token is required" if args.tokens else ", NO token is asked"))
        server.run(transport="streamable-http", port=args.http, json_response=True)
    else:
        server.run()


if __name__ == "__main__":
    main()
