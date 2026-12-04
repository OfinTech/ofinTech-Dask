"""The year in review (``analysis/review.py``): a company's year as eight cards, each from the ledger's own lines.

What this guards. The cards are made to be shown to other people, so a wrong one is wrong in public. Every figure
on them is therefore worked out by hand below, on a company invented for this file, and each card is also held to
the statements page: a card may not say something the profit and loss does not.

Two Rivers Studio does not exist. It starts on 1 January 2025 with 50,000.00 of capital.

* 2025: Northwind is invoiced 10,000.00 on the 5th of every month and pays on the 25th. Salaries 6,000.00 and rent
  2,000.00 a month. Revenue 120,000.00, costs 96,000.00, profit 24,000.00 (20%); cash ends at 74,000.00.
* 2026: Northwind is invoiced 12,000.00 a month (36,000.00 in December) and still pays in 20 days; Lakeside is
  invoiced 18,000.00 on the first day of each quarter and pays 60 days later. Salaries 8,000.00, rent 2,000.00,
  software 1,000.00 a month. Revenue 240,000.00 (twice 2025), costs 132,000.00, profit 108,000.00 (45%); cash
  ends at 182,000.00. Customers took (168,000 × 20 + 72,000 × 60) / 240,000 = 32 days to pay.
"""

from __future__ import annotations

import csv
import io
import unittest
from datetime import date, timedelta
from typing import Any

from .helpers import Harness

GL_HEAD = ["Date", "Entry", "Type", "Account code", "Account", "Account class", "Debit", "Credit", "Description",
           "Party", "Cost centre tags"]
BANK, AR = ("1000", "Bank current account", "Bank"), ("1100", "Accounts receivable", "Receivable")
EQUITY, SALES = ("3000", "Share capital", "Equity"), ("4000", "Sales", "Income")
SALARIES, RENT = ("6000", "Staff salaries", "Expense"), ("6100", "Office rent", "Expense")
SOFTWARE = ("6200", "Software subscriptions", "Expense")
_n = iter(range(1, 10_000))


def entry(day: str, debit: tuple[str, str, str], credit: tuple[str, str, str], amount: float, text: str,
          party: str = "") -> list[list[Any]]:
    ref = f"JV-{next(_n)}"
    return [[day, ref, "Journal", *debit, amount, 0, text, party, ""], [day, ref, "Journal", *credit, 0, amount, text, party, ""]]


def sale(day: str, amount: float, party: str, paid_after: int) -> list[list[Any]]:
    paid = (date.fromisoformat(day) + timedelta(days=paid_after)).isoformat()
    return entry(day, AR, SALES, amount, "Invoice", party) + entry(paid, BANK, AR, amount, "Receipt", party)


def two_rivers() -> list[list[Any]]:
    rows = [GL_HEAD, *entry("2025-01-01", BANK, EQUITY, 50000, "Capital paid in")]
    for year, monthly, salaries in ((2025, 10000, 6000), (2026, 12000, 8000)):
        for m in range(1, 13):
            month = f"{year}-{m:02d}"
            rows += sale(f"{month}-05", 36000 if (year, m) == (2026, 12) else monthly, "Northwind", 20)
            rows += entry(f"{month}-01", RENT, BANK, 2000, "Rent")
            rows += entry(f"{month}-28", SALARIES, BANK, salaries, "Salaries")
            if year == 2026:
                rows += entry(f"{month}-15", SOFTWARE, BANK, 1000, "Software")
                if m in (1, 4, 7, 10):
                    rows += sale(f"{month}-01", 18000, "Lakeside", 60)
    return rows


def as_csv(rows: list[list[Any]]) -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()


class Base(unittest.TestCase):
    until = "9999-12-31"

    def rows(self) -> list[list[Any]]:
        return [r for r in two_rivers() if r is GL_HEAD or r[0] <= self.until]

    def setUp(self) -> None:
        self.h = Harness()
        self.addCleanup(self.h.close)
        self.ws = self.h.setup_workspace(with_model=False)
        up = self.h.api("POST", f"/api/w/{self.ws}/imports", files={"file": ("gl.csv", as_csv(self.rows()))})
        self.h.api("POST", f"/api/w/{self.ws}/imports/{up['upload_id']}/commit",
                   json={"name": "General ledger", "sheet": None, "header_row": 0})

    def review(self, year: int | None = None, expect: int = 200) -> Any:
        return self.h.api("GET", f"/api/w/{self.ws}/review" + (f"?year={year}" if year else ""), expect=expect)

    def card(self, out: dict[str, Any], cid: str) -> dict[str, Any]:
        return next(c for c in out["cards"] if c["id"] == cid)


class TheYear(Base):
    def setUp(self) -> None:
        super().setUp()
        self.out = self.review()

    def test_it_is_the_latest_year_whole_and_set_against_the_same_months_of_the_year_before(self) -> None:
        o = self.out
        self.assertEqual((o["year"], o["years"], len(o["months"]), o["complete"]), (2026, [2025, 2026], 12, True))
        self.assertEqual(o["compared_with"], [f"2025-{m:02d}" for m in range(1, 13)])
        self.assertEqual([c["id"] for c in o["cards"]],
                         ["revenue", "best_month", "profit", "customers", "collection", "costs", "cash", "books"])
        self.assertEqual((o["left_out"], o["company"], o["currency"]), ([], "Acme Ltd", "GBP"))

    def test_revenue_and_its_growth(self) -> None:
        c = self.card(self.out, "revenue")
        self.assertEqual((c["total"], c["previous"], c["change"], c["lines"]), (240000.0, 120000.0, 1.0, 16))
        self.assertEqual([m["amount"] for m in c["months"]],
                         [30000.0, 12000.0, 12000.0, 30000.0, 12000.0, 12000.0, 30000.0, 12000.0, 12000.0, 30000.0, 12000.0, 36000.0])

    def test_the_best_month_and_the_quietest(self) -> None:
        c = self.card(self.out, "best_month")
        self.assertEqual(c["best"], {"month": "2026-12", "amount": 36000.0, "share": 0.15})
        self.assertEqual((c["quietest"], c["ratio"]), ({"month": "2026-02", "amount": 12000.0}, 3.0))

    def test_profit_and_the_margin_against_last_year(self) -> None:
        c = self.card(self.out, "profit")
        self.assertEqual((c["net_profit"], c["revenue"], c["costs"]), (108000.0, 240000.0, 132000.0))
        self.assertEqual((c["margin"], c["previous_margin"], c["margin_change"]), (0.45, 0.2, 0.25))
        self.assertEqual(c["lines"], 16 + 36)     # 16 revenue lines and 36 cost lines

    def test_customers_ranked_by_their_share_of_revenue(self) -> None:
        c = self.card(self.out, "customers")
        self.assertEqual(c["top"], [{"name": "Northwind", "amount": 168000.0, "share": 0.7},
                                    {"name": "Lakeside", "amount": 72000.0, "share": 0.3}])
        self.assertEqual((c["count"], c["top5_share"], c["lines"]), (2, 1.0, 16))

    def test_how_long_customers_took_to_pay(self) -> None:
        c = self.card(self.out, "collection")
        self.assertEqual((c["days"], c["settled"], c["receipts"]), (32, 240000.0, 16))
        self.assertEqual(c["slowest"], {"name": "Lakeside", "days": 60, "amount": 72000.0})
        self.assertEqual(c["fastest"], {"name": "Northwind", "days": 20, "amount": 168000.0})

    def test_the_largest_costs_their_share_and_their_change(self) -> None:
        c = self.card(self.out, "costs")
        self.assertEqual((c["total"], c["accounts"], c["lines"]), (132000.0, 3, 36))
        self.assertEqual(c["top"], [
            {"account": "6000 Staff salaries", "name": "Staff salaries", "amount": 96000.0, "share": 0.7273, "change": 0.3333},
            {"account": "6100 Office rent", "name": "Office rent", "amount": 24000.0, "share": 0.1818, "change": 0.0},
            {"account": "6200 Software subscriptions", "name": "Software subscriptions", "amount": 12000.0, "share": 0.0909,
             "change": None}])   # new this year

    def test_cash_over_the_year(self) -> None:
        c = self.card(self.out, "cash")
        self.assertEqual((c["opening"], c["change"], c["closing"]), (74000.0, 108000.0, 182000.0))
        self.assertEqual((c["burning"], c["months_left"], c["runs_out"], c["as_of"]), (False, None, None, "2026-12"))

    def test_the_books_themselves(self) -> None:
        c = self.card(self.out, "books")
        # 12 + 4 invoices and as many receipts, and 12 each of rent, salaries and software
        self.assertEqual((c["entries"], c["lines"], c["accounts"], c["balanced"]), (68, 136, 6, True))
        self.assertEqual((c["busiest_day"]["lines"], c["largest_entry"]["amount"]), (4, 36000.0))
        self.assertIn(c["busiest_day"]["date"], {"2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01"})
        self.assertEqual(self.out["lines"], 136)

    def test_no_card_says_what_the_statements_do_not(self) -> None:
        s = self.h.api("GET", f"/api/w/{self.ws}/overview/statements?month=2026-12&periods=12")
        pl = {ln["measure"]: sum(ln["values"]) for ln in s["profit_and_loss"]["lines"]}
        self.assertEqual(s["columns"], self.out["months"])
        self.assertEqual(self.card(self.out, "revenue")["total"], pl["revenue"])
        self.assertEqual(self.card(self.out, "profit")["net_profit"], pl["net_profit"])
        self.assertEqual(self.card(self.out, "cash")["closing"], s["cash_flow"][-1]["closing"])
        self.assertEqual(self.card(self.out, "cash")["change"], sum(m["net"] for m in s["cash_flow"]))

    def test_the_first_year_has_nothing_to_be_compared_with(self) -> None:
        o = self.review(2025)
        self.assertEqual((o["year"], o["compared_with"]), (2025, None))
        c = self.card(o, "revenue")
        self.assertEqual((c["total"], c["previous"], c["change"]), (120000.0, None, None))
        self.assertEqual(self.card(o, "profit")["margin_change"], None)
        self.assertEqual([t["change"] for t in self.card(o, "costs")["top"]], [None, None])

    def test_a_year_the_ledger_does_not_have_and_a_year_that_is_not_one(self) -> None:
        self.assertEqual(self.review(2031, expect=422)["error"], "no_year")
        self.h.api("GET", f"/api/w/{self.ws}/review?year=next", expect=422)


class APartYear(Base):
    until = "2026-03-31"

    def test_three_months_are_set_against_the_same_three_months(self) -> None:
        o = self.review()
        self.assertEqual((o["year"], o["months"], o["complete"]), (2026, ["2026-01", "2026-02", "2026-03"], False))
        self.assertEqual(o["compared_with"], ["2025-01", "2025-02", "2025-03"])
        c = self.card(o, "revenue")
        self.assertEqual((c["total"], c["previous"], c["change"]), (54000.0, 30000.0, 0.8))   # not against 120,000.00
        # salaries: 24,000.00 against the 18,000.00 of January to March 2025
        self.assertEqual(self.card(o, "costs")["top"][0]["change"], 0.3333)
        # Lakeside's January invoice was paid on 2 March; Northwind's three in 20 days each
        self.assertEqual(self.card(o, "collection")["days"], round((36000 * 20 + 18000 * 60) / 54000))


class AYearJustBegun(Base):
    until = "2026-02-28"

    def test_the_whole_year_before_is_shown_first(self) -> None:
        self.assertEqual(self.review()["year"], 2025)
        self.assertEqual(self.review(2026)["months"], ["2026-01", "2026-02"])


class WhatTheLedgerCannotSupport(unittest.TestCase):
    """Sales on account to nobody in particular, over two months, and no bank account at all."""

    def test_those_cards_are_left_out_and_say_why(self) -> None:
        h = Harness()
        self.addCleanup(h.close)
        ws = h.setup_workspace(with_model=False)
        rows = [GL_HEAD, *entry("2026-01-10", AR, SALES, 5000, "Invoice"), *entry("2026-02-10", AR, SALES, 7000, "Invoice")]
        up = h.api("POST", f"/api/w/{ws}/imports", files={"file": ("gl.csv", as_csv(rows))})
        h.api("POST", f"/api/w/{ws}/imports/{up['upload_id']}/commit", json={"name": "General ledger", "sheet": None, "header_row": 0})
        o = h.api("GET", f"/api/w/{ws}/review")
        self.assertEqual([c["id"] for c in o["cards"]], ["revenue", "profit", "books"])
        self.assertEqual({x["id"]: x["reason"] for x in o["left_out"]}, {
            "best_month": "few_months", "customers": "customers_not_named", "collection": "no_receipts",
            "costs": "no_costs", "cash": "no_bank_account"})

    def test_no_ledger_at_all(self) -> None:
        h = Harness()
        self.addCleanup(h.close)
        ws = h.setup_workspace(with_model=False)
        self.assertEqual(h.api("GET", f"/api/w/{ws}/review", expect=422)["error"], "no_ledger")


if __name__ == "__main__":
    unittest.main()
