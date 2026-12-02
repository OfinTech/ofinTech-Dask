"""Customer contacts: the address book the accountant fills so the Desk can reach a customer about an overdue
invoice. Keyed by the party name as it appears in the ledger, so a reminder is matched to the right customer by
name. No money figure is stored here; amounts come from the ledger when a reminder is drafted."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from ..db import new_id, now
from ..errors import Invalid, NotFound
from ..web import Ctx, Router

router = Router()

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_WHATSAPP = re.compile(r"^\+?[1-9]\d{6,14}$")   # E.164: up to 15 digits, no leading zero, optional +


def _out(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["id"], "party": row["party"], "email": row["email"], "whatsapp": row["whatsapp"],
            "consent": bool(row["consent"]), "note": row["note"], "updated_at": row["updated_at"]}


def _clean(email: str | None, whatsapp: str | None) -> tuple[str | None, str | None]:
    email = (email or "").strip() or None
    whatsapp = (whatsapp or "").strip().replace(" ", "").replace("-", "") or None
    if email and not _EMAIL.match(email):
        raise Invalid("That e-mail address does not look right.", code="bad_email")
    if whatsapp and not _WHATSAPP.match(whatsapp):
        raise Invalid("Enter the WhatsApp number in international form, e.g. +9665XXXXXXXX.", code="bad_whatsapp")
    return email, whatsapp


@router.get("/api/w/{ws}/contacts", role="viewer")
async def list_contacts(ctx: Ctx) -> dict[str, Any]:
    rows = ctx.engine.db.all("SELECT * FROM customer_contacts WHERE workspace_id = ? ORDER BY party", (ctx.ws_id,))
    return {"contacts": [_out(r) for r in rows]}


class ContactIn(BaseModel):
    party: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    whatsapp: str | None = Field(default=None, max_length=24)
    consent: bool = False
    note: str | None = Field(default=None, max_length=500)


@router.post("/api/w/{ws}/contacts", role="editor", body=ContactIn)
async def add_contact(ctx: Ctx) -> dict[str, Any]:
    b: ContactIn = ctx.body
    party = b.party.strip()
    email, whatsapp = _clean(b.email, b.whatsapp)
    if not email and not whatsapp:
        raise Invalid("Give the customer an e-mail address or a WhatsApp number.", code="no_channel")
    if ctx.engine.db.one("SELECT 1 FROM customer_contacts WHERE workspace_id = ? AND party = ?", (ctx.ws_id, party)):
        raise Invalid(f"There is already a contact for “{party}”. Edit that one instead.", code="duplicate")
    cid = new_id("ct_")
    ts = now()
    ctx.engine.db.insert("customer_contacts", {"id": cid, "workspace_id": ctx.ws_id, "party": party, "email": email,
                                               "whatsapp": whatsapp, "consent": int(b.consent),
                                               "note": (b.note or "").strip() or None, "created_by": ctx.user_id,
                                               "created_at": ts, "updated_at": ts})
    ctx.audit("contact.add", cid, {"party": party})
    return _out(ctx.engine.db.one("SELECT * FROM customer_contacts WHERE id = ?", (cid,)))


class ContactPatch(BaseModel):
    party: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    whatsapp: str | None = Field(default=None, max_length=24)
    consent: bool | None = None
    note: str | None = Field(default=None, max_length=500)


def _row(ctx: Ctx, cid: str) -> dict[str, Any]:
    row = ctx.engine.db.one("SELECT * FROM customer_contacts WHERE id = ? AND workspace_id = ?", (cid, ctx.ws_id))
    if not row:
        raise NotFound("Contact not found.")
    return row


@router.patch("/api/w/{ws}/contacts/{cid}", role="editor", body=ContactPatch)
async def edit_contact(ctx: Ctx) -> dict[str, Any]:
    cid = ctx.request.path_params["cid"]
    row = _row(ctx, cid)
    b: ContactPatch = ctx.body
    values: dict[str, Any] = {}
    if b.party and b.party.strip() != row["party"]:
        party = b.party.strip()
        if ctx.engine.db.one("SELECT 1 FROM customer_contacts WHERE workspace_id = ? AND party = ? AND id != ?",
                             (ctx.ws_id, party, cid)):
            raise Invalid(f"There is already a contact for “{party}”.", code="duplicate")
        values["party"] = party
    # email and whatsapp are validated together, from the new value where given and the stored one otherwise, so a
    # contact is never left with neither channel
    if b.email is not None or b.whatsapp is not None:
        email, whatsapp = _clean(row["email"] if b.email is None else b.email,
                                 row["whatsapp"] if b.whatsapp is None else b.whatsapp)
        if not email and not whatsapp:
            raise Invalid("A contact needs an e-mail address or a WhatsApp number.", code="no_channel")
        values["email"], values["whatsapp"] = email, whatsapp
    if b.consent is not None:
        values["consent"] = int(b.consent)
    if b.note is not None:
        values["note"] = b.note.strip() or None
    if values:
        values["updated_at"] = now()
        ctx.engine.db.update("customer_contacts", cid, values, workspace_id=ctx.ws_id)
        ctx.audit("contact.update", cid, {k: v for k, v in values.items() if k != "updated_at"})
    return _out(_row(ctx, cid))


@router.delete("/api/w/{ws}/contacts/{cid}", role="editor")
async def delete_contact(ctx: Ctx) -> None:
    cid = ctx.request.path_params["cid"]
    _row(ctx, cid)
    ctx.engine.db.execute("DELETE FROM customer_contacts WHERE id = ? AND workspace_id = ?", (cid, ctx.ws_id))
    ctx.audit("contact.delete", cid)
