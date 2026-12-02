"""The customer address book: the accountant stores an e-mail or WhatsApp number per customer, keyed to the party
name as it appears in the ledger, and the assistant can read it to address a reminder (never the amounts — those
come from the ledger)."""

from __future__ import annotations

import asyncio
import unittest
from typing import Any

from desk_engine.agent.tools import ToolContext, registry

from .helpers import Harness


class Contacts(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Harness()
        self.addCleanup(self.h.close)
        self.ws = self.h.setup_workspace(with_model=False)

    def add(self, expect: int = 200, **body: Any) -> Any:
        return self.h.api("POST", f"/api/w/{self.ws}/contacts", expect=expect, json=body)

    def test_add_edit_list_and_delete(self) -> None:
        c = self.add(party="شركة البناء الحديث", email="ar@example.com", whatsapp="+966500000000", consent=True)
        self.assertEqual((c["party"], c["email"], c["whatsapp"], c["consent"]), (
            "شركة البناء الحديث", "ar@example.com", "+966500000000", True))
        listed = self.h.api("GET", f"/api/w/{self.ws}/contacts")["contacts"]
        self.assertEqual(len(listed), 1)
        edited = self.h.api("PATCH", f"/api/w/{self.ws}/contacts/{c['id']}", json={"consent": False, "email": "new@example.com"})
        self.assertEqual((edited["email"], edited["consent"], edited["whatsapp"]), ("new@example.com", False, "+966500000000"))
        self.h.api("DELETE", f"/api/w/{self.ws}/contacts/{c['id']}", expect=204)
        self.assertEqual(self.h.api("GET", f"/api/w/{self.ws}/contacts")["contacts"], [])

    def test_a_contact_needs_at_least_one_channel_and_a_valid_one(self) -> None:
        self.add(expect=422, party="No channels")
        self.add(expect=422, party="Bad email", email="not-an-email")
        self.add(expect=422, party="Bad number", whatsapp="12345")   # too short / leading one-digit only
        self.assertEqual(self.h.api("GET", f"/api/w/{self.ws}/contacts")["contacts"], [])

    def test_one_contact_per_party(self) -> None:
        self.add(party="Acme", email="a@example.com")
        self.add(expect=422, party="Acme", email="b@example.com")
        self.assertEqual(len(self.h.api("GET", f"/api/w/{self.ws}/contacts")["contacts"]), 1)

    def test_editing_a_contact_may_not_strip_its_last_channel(self) -> None:
        c = self.add(party="Acme", email="a@example.com")
        self.h.api("PATCH", f"/api/w/{self.ws}/contacts/{c['id']}", json={"email": ""}, expect=422)

    def test_whatsapp_spaces_and_dashes_are_cleaned(self) -> None:
        c = self.add(party="Acme", whatsapp="+966 50-000-0001")
        self.assertEqual(c["whatsapp"], "+966500000001")

    def test_contacts_are_scoped_to_the_workspace(self) -> None:
        self.add(party="Acme", email="a@example.com")
        other = self.h.setup_workspace(with_model=False)
        self.assertEqual(self.h.api("GET", f"/api/w/{other}/contacts")["contacts"], [])


class ContactTool(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Harness()
        self.addCleanup(self.h.close)
        self.ws = self.h.setup_workspace(with_model=False)
        workspace = dict(self.h.engine.db.one("SELECT * FROM workspaces WHERE id = ?", (self.ws,)))
        self.user = self.h.engine.db.one("SELECT user_id FROM members WHERE workspace_id = ?", (self.ws,))["user_id"]
        self.ctx = ToolContext(self.h.engine, workspace, self.user)

    def add(self, **body: Any) -> None:
        self.h.api("POST", f"/api/w/{self.ws}/contacts", json=body)

    def tool(self, args: dict[str, Any]) -> Any:
        async def go() -> Any:
            tools = await registry.for_context(self.ctx)
            self.assertIn("customer_contacts", tools)   # offered once a contact exists
            return await tools["customer_contacts"].handler(self.ctx, args)
        return asyncio.run(go())

    def test_absent_until_there_is_a_contact(self) -> None:
        async def go() -> Any:
            return await registry.for_context(self.ctx)
        self.assertNotIn("customer_contacts", asyncio.run(go()))

    def test_reads_the_address_and_flags_missing_consent(self) -> None:
        self.add(party="شركة البناء الحديث", email="ar@example.com", whatsapp="+966500000000", consent=True)
        self.add(party="مؤسسة الواحة", email="w@example.com", consent=False)
        text = self.tool({}).for_model()
        self.assertIn("شركة البناء الحديث: email ar@example.com, WhatsApp +966500000000 (agreed to be contacted)", text)
        self.assertIn("مؤسسة الواحة: email w@example.com (NOT marked as agreed to be contacted)", text)
        self.assertIn("sent only after approval", text)

    def test_filters_by_party(self) -> None:
        self.add(party="Acme", email="a@example.com")
        self.add(party="Globex", email="g@example.com")
        text = self.tool({"parties": ["Globex"]}).for_model()
        self.assertIn("Globex", text)
        self.assertNotIn("Acme", text)

    def test_says_so_when_a_party_has_no_contact(self) -> None:
        self.add(party="Acme", email="a@example.com")
        self.assertIn("No saved contact", self.tool({"parties": ["Unknown Co"]}).for_model())


if __name__ == "__main__":
    unittest.main()
