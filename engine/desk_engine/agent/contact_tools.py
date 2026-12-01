"""Reading the customer address book, so a reminder about an overdue invoice can be addressed to the right
customer. The amounts in a reminder come from the ledger, never from here; this only answers where to send it."""

from __future__ import annotations

from typing import Any

from .tools import ToolContext, ToolOutput, registry, schema


def _has_contacts(ctx: ToolContext) -> bool:
    return ctx.engine.db.one("SELECT 1 FROM customer_contacts WHERE workspace_id = ? LIMIT 1",
                             (ctx.ws_id,)) is not None


@registry.tool("customer_contacts",
               "Where a customer can be reached about an overdue invoice: the e-mail or WhatsApp number the "
               "accountant saved, and whether the customer agreed to be contacted. Pass parties to look up only "
               "those customers (by the name as it appears in the ledger); omit it for the whole book. This gives "
               "the address only — the invoice numbers and amounts come from the receivables report.",
               schema({"parties": {"type": "array", "items": {"type": "string"},
                                   "description": "customer names to look up; omit for all"}}),
               category="finance", available=_has_contacts, offload=True)
async def _contacts(ctx: ToolContext, a: dict[str, Any]) -> ToolOutput:
    rows = ctx.engine.db.all("SELECT party, email, whatsapp, consent FROM customer_contacts WHERE workspace_id = ? "
                             "ORDER BY party", (ctx.ws_id,))
    wanted = {p.strip().lower() for p in (a.get("parties") or []) if p and p.strip()}
    if wanted:
        rows = [r for r in rows if r["party"].lower() in wanted]
    if not rows:
        if wanted:
            return ToolOutput("No saved contact for those customers. Add one under Customers, or send nothing.")
        return ToolOutput("The customer address book is empty.")
    lines = []
    for r in rows:
        channels = []
        if r["email"]:
            channels.append(f"email {r['email']}")
        if r["whatsapp"]:
            channels.append(f"WhatsApp {r['whatsapp']}")
        consent = "agreed to be contacted" if r["consent"] else "NOT marked as agreed to be contacted"
        lines.append(f"{r['party']}: {', '.join(channels)} ({consent})")
    note = ("\n\nA reminder is drafted only from these saved channels, and sent only after approval. A customer "
            "not marked as agreed to be contacted should be left out of any send unless the user says otherwise.")
    return ToolOutput("\n".join(lines) + note)
