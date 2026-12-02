"""What a real Odoo 19 showed that the hand-written stand-in of ``test_odoo_open`` did not (local run of 2 Dec
2026, Odoo 19.0 Community from source, the connector checked against the posted journal items of the same
database). The stand-in below behaves as that server did on four points:

* accounts of type ``expense_other`` exist (new in Odoo 19);
* an archived account is left out of ``search_read`` unless the context turns ``active_test`` off, while its
  posted lines stay in the books;
* rows that tie on the sort key come back in no fixed order from one page to the next;
* ``amount_total`` is in the invoice's currency, ``amount_total_signed`` in the company's.
"""

from __future__ import annotations

import asyncio
import json
import time
import unittest
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import httpx2 as httpx

from desk_engine.connectors.odoo import OdooClient, bs_place, pl_section

from .helpers import Harness
from .test_odoo_open import OdooJson2, _match

BASE = "https://books.example.com"
ACCOUNTS: dict[int, tuple[str, str, str, bool]] = {  # code, name, type, active
    1: ("400000", "Product Sales", "income", True), 2: ("600000", "Office Expenses", "expense", True),
    3: ("704000", "Loan Interest Expense", "expense_other", True), 4: ("801000", "Income Tax", "expense_other", True),
    5: ("699900", "Old Travel Expenses", "expense", False),          # archived after it was used
    6: ("101401", "Bank", "asset_cash", True), 7: ("121000", "Account Receivable", "asset_receivable", True),
    8: ("110000", "Share Capital", "equity", True),
    9: ("150000", "Digital Holdings", "asset_digital", True),         # a type no Odoo has yet: placed by its prefix
}
LINES = [  # date, account, balance (debit − credit)
    ("2026-01-05", 6, 50000.0), ("2026-01-05", 8, -50000.0), ("2026-01-10", 7, 10000.0), ("2026-01-10", 1, -10000.0),
    ("2026-01-20", 2, 1500.0), ("2026-01-20", 6, -1500.0),
    ("2026-02-10", 3, 1200.0), ("2026-02-10", 4, 3300.0), ("2026-02-10", 6, -4500.0),
    ("2026-02-15", 5, 321.0), ("2026-02-15", 6, -321.0), ("2026-02-20", 9, 2000.0), ("2026-02-20", 6, -2000.0),
]


def _move(i: int, **kw: Any) -> dict[str, Any]:
    total = kw.pop("total", 100.0 + i % 7)
    return {"id": i, "name": f"INV/2026/{i:05d}", "partner_id": [9, "Acme Trading"], "invoice_date": "2026-03-01",
            "invoice_date_due": "2026-03-31", "currency_id": [1, "USD"], "amount_total": total, "amount_residual": total,
            "amount_total_signed": total, "amount_residual_signed": total, "payment_state": "not_paid",
            "move_type": "out_invoice", "state": "posted", "company_id": 1} | kw


# 1,100 invoices on three dates: three pages of 500, with hundreds of ties on the date
MANY = [_move(i, invoice_date=f"2026-03-0{1 + i % 3}") for i in range(1, 1101)]
FOREIGN = [
    _move(2001, name="INV/2026/EUR1", currency_id=[2, "EUR"], total=2000.0, amount_total_signed=2500.0,
          amount_residual_signed=2500.0),
    _move(2002, name="RINV/2026/EUR1", currency_id=[2, "EUR"], total=300.0, amount_total_signed=-375.0,
          amount_residual_signed=-375.0, move_type="out_refund"),
]


class Books:
    key: str = OdooJson2().key   # the value the stand-in of test_odoo_open accepts

    def __init__(self, moves: list[dict[str, Any]]) -> None:
        self.moves = moves
        self.orders: list[str] = []

    def lines(self, domain: list[Any]) -> list[dict[str, Any]]:
        rows = [{"id": i + 1, "date": d, "account_id": acc, "balance": bal, "company_id": 1, "parent_state": "posted"}
                for i, (d, acc, bal) in enumerate(LINES)]
        return [r for r in rows if _match(r, domain)]

    def search_read(self, model: str, body: dict[str, Any]) -> list[dict[str, Any]]:
        domain, offset, limit = body.get("domain", []), body.get("offset", 0), body.get("limit", 80)
        if model == "res.company":
            return [{"id": 1, "name": "Acme Inc", "currency_id": [1, "USD"]}]
        if model == "account.account":
            every = body["context"].get("active_test") is False
            return [{"id": i, "code": c, "name": n, "account_type": t} for i, (c, n, t, active) in ACCOUNTS.items()
                    if active or every]
        if model == "account.analytic.account":
            return []
        if model == "account.move":
            order = body.get("order", "")
            self.orders.append(order)
            rows = sorted((m for m in self.moves if _match(m, domain)), key=lambda m: m["id"],
                          reverse="id" in order or (offset // limit) % 2 == 1)   # no id in the order: ties flip per page
            rows.sort(key=lambda m: m["invoice_date"], reverse=True)             # stable: keeps the tie order above
            return rows[offset: offset + limit]
        if model == "account.move.line":
            return [r | {"account_id": [r["account_id"], ACCOUNTS[r["account_id"]][1]], "move_id": [r["id"], "MISC/1"],
                         "move_name": f"MISC/{r['id']}", "journal_id": [1, "Miscellaneous"], "name": "line",
                         "debit": max(r["balance"], 0.0), "credit": max(-r["balance"], 0.0), "partner_id": False,
                         "analytic_distribution": False} for r in self.lines(domain)][offset: offset + limit]
        raise KeyError(model)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") != f"bearer {self.key}":
            return httpx.Response(401, json="Invalid apikey")
        _, _, _, model, method = urlsplit(str(request.url)).path.split("/")
        body = json.loads(request.content)
        if method == "context_get":
            return httpx.Response(200, json={"lang": "en_US"})
        if method == "search_read":
            return httpx.Response(200, json=self.search_read(model, body))
        if method == "formatted_read_group":
            sums: dict[int, float] = {}
            for r in self.lines(body["domain"]):
                sums[r["account_id"]] = sums.get(r["account_id"], 0.0) + r["balance"]
            return httpx.Response(200, json=[{"account_id": [a, ACCOUNTS[a][1]], "balance:sum": v} for a, v in sums.items()])
        return httpx.Response(404, json=f"{model}.{method} not found")


class RealBooks(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Harness()
        self.addCleanup(self.h.close)
        self.ws = self.h.setup_workspace(with_model=False)

    def client(self, moves: list[dict[str, Any]]) -> OdooClient:
        self.books = Books(moves)
        self.h.router.add("POST", BASE + "/", self.books)
        return OdooClient(self.h.engine, base_url=BASE, api_key=Books.key, api="json2", company_id=1)

    def test_other_expenses_are_part_of_the_profit_and_loss(self) -> None:
        pl = asyncio.run(self.client([]).profit_and_loss(date(2026, 1, 1), date(2026, 2, 28)))
        feb = {(r["section"], r["account"]): r["amount"] for r in pl if r["period"] == "2026-02-01"}
        self.assertEqual(feb[("Other expenses", "704000 Loan Interest Expense")], 1200.0)
        self.assertEqual(feb[("Other expenses", "801000 Income Tax")], 3300.0)

    def test_an_archived_account_keeps_its_lines(self) -> None:
        c = self.client([])
        pl = asyncio.run(c.profit_and_loss(date(2026, 2, 1), date(2026, 2, 28)))
        self.assertIn(("Expenses", "699900 Old Travel Expenses", 321.0), {(r["section"], r["account"], r["amount"]) for r in pl})
        gl = asyncio.run(c.journal_lines(date(2026, 2, 15), date(2026, 2, 15)))
        travel = next(r for r in gl if r["debit"] == 321.0)
        self.assertEqual((travel["account_code"], travel["account"], travel["account_class"]),
                         ("699900", "Old Travel Expenses", "Expense"))

    def test_the_balance_sheet_balances_with_every_account_placed(self) -> None:
        bs = asyncio.run(self.client([]).balance_sheet(date(2026, 2, 28)))
        total = {s: round(sum(r["amount"] for r in bs if r["section"] == s), 2) for s in ("Assets", "Liabilities", "Equity")}
        self.assertEqual(total, {"Assets": 53679.0, "Liabilities": 0.0, "Equity": 53679.0})
        by_account = {r["account"]: (r["group"], r["amount"]) for r in bs}
        self.assertEqual(by_account["Unallocated earnings (P&L to date)"][1], 3679.0)   # 10,000 − 1,500 − 4,500 − 321
        self.assertEqual(by_account["150000 Digital Holdings"], ("Other assets", 2000.0))

    def test_an_unknown_account_type_is_placed_by_its_prefix(self) -> None:
        self.assertEqual((pl_section("expense_other"), pl_section("expense_new"), pl_section("income_new")),
                         ("Other expenses", "Other expenses", "Other income"))
        self.assertEqual((bs_place("liability_new"), bs_place("equity_new")),
                         (("Liabilities", "Other liabilities"), ("Equity", "Equity")))
        self.assertIsNone(pl_section("asset_cash"))
        self.assertIsNone(pl_section("off_balance"))
        self.assertIsNone(bs_place("off_balance"))     # off-balance accounts are in neither statement
        self.assertIsNone(bs_place("expense_other"))

    def test_no_invoice_repeats_or_goes_missing_across_pages(self) -> None:
        c = self.client(MANY)
        inv = asyncio.run(c.invoices(open_only=False))
        self.assertEqual(len(inv), 1100)
        self.assertEqual(len({r["number"] for r in inv}), 1100)
        self.assertEqual(round(sum(r["total"] for r in inv), 2), round(sum(m["amount_total"] for m in MANY), 2))
        self.assertTrue(all("id" in order for order in self.books.orders))

        async def by_date_only() -> list[str]:   # the order the connector used to send: the stand-in then repeats rows
            names: list[str] = []
            for offset in (0, 500, 1000):
                rows = await c.call("account.move", "search_read", domain=[], fields=["name"], limit=500, offset=offset,
                                    order="invoice_date desc")
                names += [r["name"] for r in rows]
            return names

        names = asyncio.run(by_date_only())
        self.assertEqual(len(names), 1100)
        self.assertLess(len(set(names)), 1100)

    def test_a_foreign_currency_invoice_is_in_its_own_currency(self) -> None:
        inv = {r["number"]: r for r in asyncio.run(self.client(FOREIGN).invoices(open_only=False))}
        self.assertEqual((inv["INV/2026/EUR1"]["currency"], inv["INV/2026/EUR1"]["total"], inv["INV/2026/EUR1"]["balance"]),
                         ("EUR", 2000.0, 2000.0))     # not the 2,500.00 it is worth in the company's currency
        self.assertEqual((inv["RINV/2026/EUR1"]["total"], inv["RINV/2026/EUR1"]["status"]), (-300.0, "Credit note Open"))

    def test_the_synced_statements_carry_them(self) -> None:
        h, ws = self.h, self.ws
        self.client(FOREIGN)
        conn = h.api("POST", f"/api/w/{ws}/connections/odoo", json={"base_url": BASE, "api_key": Books.key, "company_id": 1})
        self.assertEqual(conn["label"], "Odoo: Acme Inc")
        for _ in range(200):
            ds = {d["name"]: d for d in h.api("GET", f"/api/w/{ws}/datasets")}
            if len(ds) >= 5:
                break
            time.sleep(0.03)
        rows = lambda name: h.api("GET", f"/api/w/{ws}/datasets/{ds[f'Odoo: Acme Inc · {name}']['id']}")["rows"]  # noqa: E731
        net = {str(r[0])[:7]: r[3] for r in rows("Profit and loss") if r[1] == "Net profit"}
        self.assertEqual((net["2026-01"], net["2026-02"]), (8500.0, -4821.0))    # February: −1,200 − 3,300 − 321
        classes = {r[3]: r[5] for r in rows("General ledger")}
        self.assertEqual((classes["704000"], classes["699900"]), ("Other expense", "Expense"))
        eur = next(r for r in rows("Invoices") if r[0] == "INV/2026/EUR1")
        self.assertEqual((eur[4], eur[5], eur[6]), ("EUR", 2000.0, 2000.0))


if __name__ == "__main__":
    unittest.main()
