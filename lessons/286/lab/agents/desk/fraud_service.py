"""The fraud team's agent: its own program, its own agent card, reached over A2A.

It answers one question, "is this buyer part of a ring?", from stage 6's graph of buyers, cards, devices and
addresses (Neo4j, read only). It is a second agent, not a helper inside the support agent: its own prompt, its own
tool, its own data. The support agent cannot read the graph; it can only ask this service.

    GET  /.well-known/agent-card.json    the card: who this agent is and what it can do
    POST /a2a                            A2A over JSON-RPC: SendMessage, GetTask ...
"""
import asyncio
import json
import os

from langchain.agents import create_agent
from langchain.tools import tool
from neo4j import READ_ACCESS, GraphDatabase

from desk.common import make_model

STEPS = int(os.environ.get("FRAUD_STEPS", "6"))      # a step is buyer -> a card, device or address -> another buyer
A2A_SECONDS = float(os.environ.get("FRAUD_A2A_SECONDS", "0"))
SYSTEM = ("You are the fraud team's agent at a ticket seller. You answer one question: is this buyer part of a ring "
          "of accounts that share cards, devices and addresses? Look it up in the graph with your tool. Answer in one "
          "line that starts with RING or NO RING. Never guess.")

graph = GraphDatabase.driver(os.environ.get("GRAPH_URL", "bolt://s6-graph:7687"), auth=None)

WHO_USES = ("MATCH (t:Thing)<-[:USES]-(b:Buyer) WHERE t.token IN $tokens "
            "RETURN DISTINCT b.buyer AS buyer, t.kind AS kind, t.token AS token ORDER BY buyer")
# A step is two relationships (buyer -> thing <- buyer), so N steps are up to 2N relationships, as in stage 6.
REACH = ("MATCH (b:Buyer) WHERE b.buyer IN $buyers "
         "MATCH (b)-[:USES*1..%d]-(o:Buyer) WHERE NOT o.buyer IN $buyers "
         "RETURN count(DISTINCT o.buyer) AS connected")
# Count the buyers' numbers, not the nodes: on Neo4j 2026.10.2 Community, "RETURN count(DISTINCT o)" alone gave 347 here
# for a list of 135 buyers (stage 7's record, trap 1), while count(DISTINCT o.buyer) and the list itself agreed.


@tool
def graph_connections(card: str, device: str, addr: str) -> str:
    """Look up a card, a device and an address in the graph: which known buyers used them, and how many other
    buyers are connected to those buyers through shared cards, devices and addresses."""
    tokens = [t for t in (card, device, addr) if t]
    with graph.session(database="neo4j", default_access_mode=READ_ACCESS) as s:
        users = [dict(r) for r in s.run(WHO_USES, tokens=tokens)]
        buyers = sorted({u["buyer"] for u in users})
        connected = s.run(REACH % (2 * STEPS), buyers=buyers).single()["connected"] if buyers else 0
    return json.dumps({"tokens_asked": tokens, "buyers_using_them": users, "steps": STEPS, "connected": connected})


agent = create_agent(model=make_model("fraud-agent"), tools=[graph_connections], system_prompt=SYSTEM)


def answer(question: str) -> str:
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    return result["messages"][-1].content


# ---------------------------------------------------------------- the agent over A2A
from a2a.helpers import new_task_from_user_message, new_text_part  # noqa: E402
from a2a.server.agent_execution import AgentExecutor, RequestContext  # noqa: E402
from a2a.server.events import EventQueue  # noqa: E402
from a2a.server.request_handlers import DefaultRequestHandler  # noqa: E402
from a2a.server.routes import add_a2a_routes_to_fastapi, create_agent_card_routes, create_jsonrpc_routes  # noqa: E402
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater  # noqa: E402
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill  # noqa: E402
from fastapi import FastAPI  # noqa: E402

CARD = AgentCard(
    name="Fraud team agent",
    description="Says whether a buyer is part of a ring of accounts that share cards, devices and addresses.",
    version="0.1.0",
    supported_interfaces=[AgentInterface(url=os.environ.get("FRAUD_SELF_URL", "http://ag-fraud:8000") + "/a2a",
                                         protocol_binding="JSONRPC", protocol_version="1.0")],
    capabilities=AgentCapabilities(streaming=False),
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    skills=[AgentSkill(id="ring-check", name="Is this buyer part of a ring?",
                       description="Give the buyer's email and the card, device and address tokens of a purchase. "
                                   "The answer is one line that starts with RING or NO RING.",
                       tags=["fraud", "graph"],
                       examples=["Is this buyer part of a ring? email: a@example.com, card: card_0001, "
                                 "device: dev_0001, addr: addr_0001"])],
)


class FraudExecutor(AgentExecutor):
    """What the A2A library calls for each incoming message: open a task, run our agent, report the answer."""

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.start_work()
        await asyncio.sleep(A2A_SECONDS)
        text = await asyncio.to_thread(answer, context.get_user_input())
        await updater.add_artifact([new_text_part(text)], name="answer")
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()


app = FastAPI(title="Fraud team agent")


@app.get("/health")
def health():
    return {"ok": True, "agent": "fraud-agent"}


handler = DefaultRequestHandler(agent_executor=FraudExecutor(), task_store=InMemoryTaskStore(), agent_card=CARD)
add_a2a_routes_to_fastapi(app, agent_card_routes=create_agent_card_routes(CARD),
                          jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/a2a"))
