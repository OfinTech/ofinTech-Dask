"""`check_invoice` (agent/invoice_tools.py): the figures read off an invoice, held to the document's text in code.

The case it was written for (production, 5 Dec 2026): a photographed simplified tax invoice — subtotal 399.99,
VAT 15% 60.00, total 459.99 — came back from the assistant as VAT 0.00 and total 399.99, under a "net + tax =
total ✓" the assistant wrote itself. The texts below are invented and shaped like that OCR output: Arabic-Indic
dates, the rate printed "%15", the figures out of order. No real document, supplier or number is used.
"""

from __future__ import annotations

import asyncio
import unittest

from desk_engine.agent.invoice_tools import amounts_in, check_invoice, dates_in, rates_in
from desk_engine.agent.tools import ToolContext, registry

from .helpers import Harness

RECEIPT = """[page 1] مؤسسة الواحة للتجارة الرقم الضريبي : 399999999900003 فاتورة ضريبية مبسطة رقم 12345
التاريخ : ٢٠٢٦/١١/٢٩ ٠٩:٣٢:٤٥ نوع الفاتورة نقدا 0.00 نقدا 459.99 شبكة
عصير 10 1.57 15.00 2.35 15.65 18.00 قهوة 2 46.96 15.00 14.09 93.91 108.00
الاجمالي 399.99 الخصم 0.00 %15 القيمة المضافة 60.00 الصافي 459.99"""


class TheCaseItWasWrittenFor(unittest.TestCase):
    def test_tax_set_to_zero_to_make_the_sum_hold_is_not_verified(self) -> None:
        v = check_invoice(RECEIPT, {"net": 399.99, "tax": 0, "total": 399.99})
        self.assertFalse(v["verified"])
        self.assertIn("The document prints 15%, but the tax given is 0.00.", v["problems"])
        self.assertIn("The text also shows 459.99, which is 399.99 plus 15%: the total given may be the amount "
                      "before tax.", v["problems"])
        self.assertIn("tax 60.00 (15% of 399.99) is in the text.", v["suggestions"])
        self.assertIn("total 459.99 (399.99 plus 15%) is in the text.", v["suggestions"])
        self.assertIn("the text holds the date 2026-11-29.", v["suggestions"])

    def test_the_right_figures_are_verified(self) -> None:
        v = check_invoice(RECEIPT, {"net": 399.99, "tax": 60.00, "total": 459.99, "invoice_date": "2026-11-29",
                                    "lines": [18.00, 108.00, 273.99]})
        self.assertEqual((v["verified"], v["problems"]), (True, []))

    def test_tax_left_empty_is_said_not_passed(self) -> None:
        v = check_invoice(RECEIPT, {"net": 399.99, "total": 459.99})
        self.assertFalse(v["verified"])
        self.assertIn("Not given: tax.", v["problems"])


class EachRule(unittest.TestCase):
    def test_an_amount_not_in_the_text(self) -> None:
        v = check_invoice(RECEIPT, {"net": 400.00, "tax": 60.00, "total": 460.00})
        self.assertIn("net 400.00 is not in the document's text.", v["problems"])
        self.assertIn("total 460.00 is not in the document's text.", v["problems"])

    def test_a_sum_that_does_not_hold(self) -> None:
        text = "Invoice 7 VAT 15% Subtotal 1,000.00 VAT 150.00 Total 1,160.00"
        v = check_invoice(text, {"net": 1000, "tax": 150, "total": 1160})
        self.assertIn("net 1,000.00 + tax 150.00 = 1,150.00, not the total 1,160.00.", v["problems"])

    def test_a_tax_that_is_not_the_printed_rate(self) -> None:
        text = "Tax invoice VAT 15% Subtotal 200.00 VAT 20.00 Total 220.00"
        v = check_invoice(text, {"net": 200, "tax": 20, "total": 220})
        self.assertIn("tax 20.00 is 10.00% of net 200.00; the document prints 15%.", v["problems"])

    def test_a_zero_rated_invoice_with_no_tax_is_verified(self) -> None:
        text = "Tax invoice. VAT 0% zero-rated export. Subtotal 1,000.00 VAT 0.00 Total 1,000.00"
        self.assertTrue(check_invoice(text, {"net": 1000, "tax": 0, "total": 1000})["verified"])

    def test_a_receipt_with_no_tax_at_all_is_verified(self) -> None:
        text = "Corner Shop receipt 3 items Subtotal 42.50 Total 42.50"
        self.assertTrue(check_invoice(text, {"net": 42.5, "tax": 0, "total": 42.5})["verified"])

    def test_lines_that_add_up_and_lines_that_do_not(self) -> None:
        self.assertTrue(check_invoice(RECEIPT, {"net": 399.99, "tax": 60, "total": 459.99, "lines": [399.99]})["verified"])
        v = check_invoice(RECEIPT, {"net": 399.99, "tax": 60, "total": 459.99, "lines": [18.00, 108.00]})
        self.assertIn("The 2 lines add up to 126.00, which is neither the net nor the total.", v["problems"])

    def test_a_date_not_in_the_text(self) -> None:
        v = check_invoice(RECEIPT, {"net": 399.99, "tax": 60, "total": 459.99, "invoice_date": "2026-11-28"})
        self.assertIn("The date 2026-11-28 is not in the document's text (it holds 2026-11-29).", v["problems"])


class Reading(unittest.TestCase):
    def test_amounts_rates_and_dates_in_either_script(self) -> None:
        self.assertEqual(amounts_in("الصافي ٤٥٩٫٩٩ و 1,234.50 و 7 و 3.5"), [459.99, 1234.5])
        self.assertEqual((rates_in("%15 القيمة"), rates_in("VAT 5 %"), rates_in("0.00 %15"), rates_in("0% VAT")),
                         ([15.0], [5.0], [15.0], []))
        self.assertEqual(dates_in("٢٠٢٦/١١/٢٩ and 05-12-2026 and 2026-13-40"), ["2026-11-29", "2026-12-05"])


class TheTool(unittest.TestCase):
    """Through the registry, on a document uploaded the way a chat attachment is: it reads the document's text
    itself, so the assistant cannot hand it a different one."""

    def test_it_reads_the_stored_text_and_says_not_verified(self) -> None:
        h = Harness()
        self.addCleanup(h.close)
        ws = h.setup_workspace(with_model=False)
        r = h.api("POST", f"/api/w/{ws}/documents", files=[("files", ("receipt.txt", RECEIPT.encode()))])
        h.settle()
        doc = r["added"][0]["id"]
        workspace = dict(h.engine.db.one("SELECT * FROM workspaces WHERE id = ?", (ws,)))
        user = h.engine.db.one("SELECT user_id FROM members WHERE workspace_id = ?", (ws,))["user_id"]
        ctx = ToolContext(h.engine, workspace, user)

        async def run(args: dict) -> str:
            tools = await registry.for_context(ctx)
            return (await tools["check_invoice"].handler(ctx, args)).for_model()

        wrong = asyncio.run(run({"document_id": doc, "net": 399.99, "tax": 0, "total": 399.99}))
        self.assertIn("NOT VERIFIED", wrong)
        self.assertIn("do not mark the invoice as checked", wrong)
        self.assertIn("- tax 60.00 (15% of 399.99) is in the text.", wrong)
        right = asyncio.run(run({"document_id": doc, "net": 399.99, "tax": 60, "total": 459.99, "invoice_date": "2026-11-29"}))
        self.assertIn("VERIFIED: the figures agree with each other and with the document's text.", right)


if __name__ == "__main__":
    unittest.main()
