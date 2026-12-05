"""`check_invoice`: holds the figures read off an invoice to the document's own text, in code.

Why it exists. Asked to extract a photographed Saudi simplified tax invoice (subtotal 399.99, VAT 60.00, total
459.99), the assistant read the OCR text, wrote VAT 0.00 and total 399.99, and then wrote "net + tax = total ✓"
under it (production, 5 Dec 2026). The sum did hold — because the tax had been set to make it hold. A check the
model writes about its own figures is not a check. This one is done here, against the text the document was read
into, and the assistant is told to report its verdict as it is given.

What it checks, and nothing else:
* every amount given is in the document's text;
* net + tax = total, to the cent;
* a document that speaks of VAT, or prints a tax rate, with a tax of zero or none;
* the tax against the rates the document prints;
* an amount in the text that is the given total plus a printed rate (the total was taken before tax);
* the lines, when given, add up to the net or the total;
* the date, when given, is in the text, and the dates the text holds when it is not.

"Verified" means only that: the figures agree with each other and with the text. It cannot see what the OCR
did not read, so a missing figure stays missing and is said to be.
"""

from __future__ import annotations

import re
from typing import Any

from .knowledge_tools import _has_docs
from .tools import ToolContext, ToolOutput, registry, schema

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_AMOUNT = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![\d])")
# "15%" and, as Arabic receipts print it, "%15"; a % that belongs to the number after it is not read twice
_RATE = re.compile(r"(?<![\d.%٪])(\d{1,2}(?:\.\d{1,2})?)\s*[%٪](?!\s*\d)|[%٪]\s*(\d{1,2}(?:\.\d{1,2})?)(?![\d.])")
_ZERO_RATED = re.compile(r"(?<![\d.])0(?:\.0+)?\s*[%٪](?!\s*\d)|[%٪]\s*0(?:\.0+)?(?![\d.])|zero[- ]rated|exempt|"
                         r"معف[ىي]|صفري|غير خاضع", re.IGNORECASE)
_TAX_WORDS = re.compile(r"ضريب|القيمة المضافة|\bVAT\b|\bTAX\b|\bGST\b|tax invoice", re.IGNORECASE)
_DATE = re.compile(r"(?<!\d)(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})(?!\d)|(?<!\d)(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})(?!\d)")
CENT = 0.005


def normalise(text: str) -> str:
    """Arabic-Indic and Persian digits to ASCII, and their decimal and thousands marks to . and ,"""
    return (text or "").translate(_DIGITS)


def amounts_in(text: str) -> list[float]:
    """Every amount written with two decimals, thousands commas allowed."""
    return [float(m.group(1).replace(",", "") + "." + m.group(2)) for m in _AMOUNT.finditer(normalise(text))]


def rates_in(text: str) -> list[float]:
    """Percentages printed in the text that could be a tax rate (above 0 and at most 30)."""
    rates = {float(m.group(1) or m.group(2)) for m in _RATE.finditer(normalise(text))}
    return sorted(r for r in rates if 0 < r <= 30)


def dates_in(text: str) -> list[str]:
    out: list[str] = []
    for m in _DATE.finditer(normalise(text)):
        y, mo, d = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(6), m.group(5), m.group(4))
        if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
            iso = f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
            if iso not in out:
                out.append(iso)
    return out


def _has(values: list[float], v: float) -> bool:
    return any(abs(a - v) < CENT for a in values)


def _fmt(v: float) -> str:
    return f"{v:,.2f}"


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return round(float(normalise(str(v)).replace(",", "")), 2)
    except ValueError:
        return None


def check_invoice(text: str, fields: dict[str, Any]) -> dict[str, Any]:
    """The verdict on the figures in ``fields`` against ``text``. Pure: the same text and figures give the same
    verdict."""
    found = amounts_in(text)
    rates = rates_in(text)
    tax_doc = bool(_TAX_WORDS.search(text or "")) or bool(rates)
    net, tax, total = _num(fields.get("net")), _num(fields.get("tax")), _num(fields.get("total"))
    lines = [x for x in (_num(v) for v in fields.get("lines") or []) if x is not None]
    problems: list[str] = []
    suggestions: list[str] = []

    for name, v in (("net", net), ("tax", tax), ("total", total)):
        if v is not None and abs(v) >= CENT and not _has(found, v):
            problems.append(f"{name} {_fmt(v)} is not in the document's text.")
    if net is not None and tax is not None and total is not None and abs(net + tax - total) >= CENT + 0.005:
        problems.append(f"net {_fmt(net)} + tax {_fmt(tax)} = {_fmt(net + tax)}, not the total {_fmt(total)}.")

    tried = rates or ([15.0] if tax_doc else [])
    zero_rated = bool(_ZERO_RATED.search(normalise(text)))
    if tax_doc and (tax is None or abs(tax) < CENT) and not (zero_rated and tax is not None):
        said = f"prints {', '.join(f'{r:g}%' for r in rates)}" if rates else "speaks of VAT"
        problems.append(f"The document {said}, but the tax given is {'none' if tax is None else '0.00'}.")
        base = net if net is not None else total
        for r in tried:
            if base is None:
                break
            t = round(base * r / 100, 2)
            if _has(found, t):
                suggestions.append(f"tax {_fmt(t)} ({r:g}% of {_fmt(base)}) is in the text.")
            if _has(found, round(base + t, 2)):
                suggestions.append(f"total {_fmt(base + t)} ({_fmt(base)} plus {r:g}%) is in the text.")
    elif tax is not None and net is not None and abs(tax) >= CENT and rates:
        if not any(abs(net * r / 100 - tax) <= 0.02 for r in rates):
            problems.append(f"tax {_fmt(tax)} is {tax / net * 100:.2f}% of net {_fmt(net)}; the document prints "
                            f"{', '.join(f'{r:g}%' for r in rates)}.")
    if total is not None and tax is not None and abs(tax) < CENT and not zero_rated:
        for r in tried:
            bigger = round(total * (1 + r / 100), 2)
            if _has(found, bigger):
                problems.append(f"The text also shows {_fmt(bigger)}, which is {_fmt(total)} plus {r:g}%: the total "
                                f"given may be the amount before tax.")
                break

    if lines:
        s = round(sum(lines), 2)
        if not ((net is not None and abs(s - net) < CENT + 0.005) or (total is not None and abs(s - total) < CENT + 0.005)):
            problems.append(f"The {len(lines)} lines add up to {_fmt(s)}, which is neither the net nor the total.")

    in_text = dates_in(text)
    date = (fields.get("invoice_date") or "").strip()
    if date:
        got = dates_in(date)
        if not got:
            problems.append(f"The date “{date}” is not a date this check can read; write it YYYY-MM-DD.")
        elif got[0] not in in_text:
            problems.append(f"The date {got[0]} is not in the document's text"
                            + (f" (it holds {', '.join(in_text)})." if in_text else "."))
    elif in_text:
        suggestions.append(f"the text holds the date{'s' if len(in_text) > 1 else ''} {', '.join(in_text)}.")

    missing = [n for n, v in (("net", net), ("tax", tax), ("total", total)) if v is None]
    if missing:
        problems.append(f"Not given: {', '.join(missing)}.")
    return {"verified": not problems, "problems": problems, "suggestions": suggestions,
            "amounts_in_text": len(found), "rates_in_text": rates}


@registry.tool("check_invoice",
               "Check the figures read off an invoice against the document's own text, in code: amounts present, "
               "net + tax = total, VAT where the document speaks of VAT, the rate, line sums and the date. Call it for "
               "every invoice you extract and report its verdict exactly as it returns it; never write your own ✓.",
               schema({"document_id": {"type": "string", "description": "the document the invoice was read from"},
                       "net": {"type": "number", "description": "amount before tax"},
                       "tax": {"type": "number", "description": "VAT or sales tax; 0 only if the invoice says so"},
                       "total": {"type": "number", "description": "amount including tax"},
                       "invoice_date": {"type": "string", "description": "YYYY-MM-DD"},
                       "lines": {"type": "array", "items": {"type": "number"},
                                 "description": "each line's amount, if the lines were read"}}, ["document_id"]),
               category="knowledge", available=_has_docs)
async def _check(ctx: ToolContext, a: dict[str, Any]) -> ToolOutput:
    doc = ctx.engine.knowledge.get(ctx.ws_id, a["document_id"])
    if doc["status"] != "indexed":
        return ToolOutput(f"“{doc['name']}” has not been read yet ({doc['status']}); the invoice cannot be checked.")
    text = ctx.engine.knowledge.text(ctx.ws_id, doc["id"], max_chars=200_000)
    verdict = check_invoice(text, a)
    head = "VERIFIED: the figures agree with each other and with the document's text." if verdict["verified"] else (
        "NOT VERIFIED. Show the figures as unconfirmed, say why below, and do not mark the invoice as checked.")
    body = [f"Invoice check on “{doc['name']}”: {head}"]
    body += [f"- {p}" for p in verdict["problems"]]
    if verdict["suggestions"]:
        body.append("What the text does hold:")
        body += [f"- {s}" for s in verdict["suggestions"]]
    return ToolOutput("\n".join(body), [], verdict)
