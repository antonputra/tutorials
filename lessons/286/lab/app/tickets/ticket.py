"""The ticket: a PDF, emailed to the buyer. Called inside the purchase, or later by a worker."""
import base64

import httpx
from fpdf import FPDF

from . import config, store


def make_pdf(order: dict, ev: dict) -> bytes:
    """Draw the ticket. This is work for the CPU: nothing else runs in this process meanwhile."""
    pdf = FPDF(format=(200, 80))
    pdf.set_auto_page_break(False)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "ADMIT ONE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 13)
    pdf.cell(0, 8, f"{ev['name']} at {ev['venue']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, ev["starts_at"].strftime("%A, %B %-d, %Y, %-I:%M %p"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, store.seat_label(ev, order["seat_id"]), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Order {order['id']}  ${ev['price_cents'] / 100:.2f}  {order['email']}",
             new_x="LMARGIN", new_y="NEXT")
    pdf.code39(f"*{order['id']:08d}*", x=10, y=58, w=1.2, h=14)
    return bytes(pdf.output())


async def send(http: httpx.AsyncClient, order_id: int) -> None:
    """Make the PDF and hand it to the email service. Raises when the email service does not take it."""
    order = await store.order(order_id)
    ev = await store.event(order["event_id"])
    pdf = make_pdf(order, ev)
    headers = {"Idempotency-Key": f"ticket-{order_id}"} if config.IDEMPOTENT_MAIL == "on" else {}
    reply = await http.post(
        f"{config.MAIL_URL}/send",
        json={
            "order": order_id,
            "to": order["email"],
            "subject": f"Your ticket: {ev['name']}, {store.seat_label(ev, order['seat_id'])}",
            "pdf": base64.b64encode(pdf).decode(),
        },
        headers=headers,
        timeout=config.MAIL_TIMEOUT,
    )
    reply.raise_for_status()
