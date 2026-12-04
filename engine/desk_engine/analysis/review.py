"""The year in review: a company's year as a handful of figures a person would show someone else.

Eight cards — revenue, the best month, profit, the largest customers, how long customers took to pay, the largest
costs, cash, and the books themselves — each worked out here from the general ledger's own lines, with the number
of lines it came from beside it. Nothing is estimated and no model is asked: a card that the ledger cannot support
(no customer named on the revenue lines, no bank account) is left out and the reason is given, rather than filled
with something plausible.

The figures are the product's own. Revenue, costs, profit and cash are the measures ``Ledger`` already computes
for the statements and the overview, summed over the year's months; the runway is ``runway.cash_runway``; how long
customers took to pay is the same first-in-first-out allocation of receipts to invoices that the receivables page
uses, with the days between the two kept instead of thrown away. So a card cannot disagree with a statement.

A comparison with the year before is made only over the same months of that year, and only when the ledger holds
every one of them: eleven months of this year against twelve of the last would be a growth figure that is wrong
by construction.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import TYPE_CHECKING, Any

from ..costcentres.rules import norm
from ..errors import Invalid
from .ledger import Ledger
from .roles import INCOME_ROLES, PL_ROLES, account_key
from .runway import cash_runway

if TYPE_CHECKING:
    from ..app import Engine

COST_ROLES = [r for r in PL_ROLES if r not in INCOME_ROLES]
MIN_MONTHS = 3          # a year with fewer months than this is not offered first when an earlier year is whole
NAMED_SHARE = 0.5       # the share of revenue lines that must name a customer before customers are ranked
SLOW_MIN_SHARE = 0.01   # a customer is "the slowest" only on at least this share of what was settled in the year


def _r(v: float | None, digits: int = 2) -> float | None:
    return None if v is None else round(v, digits)


def _share(part: float, whole: float) -> float | None:
    return round(part / whole, 4) if whole > 0 else None


def _change(now: float, before: float | None) -> float | None:
    """Growth on the year before; None when there was nothing, or a loss, to grow from."""
    if before is None or before <= 0:
        return None
    return round(now / before - 1, 4)


class Review:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def get(self, ws_id: str, workspace: dict[str, Any], year: int | None = None) -> dict[str, Any]:
        led, meta = self.engine.analysis.load(ws_id)
        if not led.months:
            raise Invalid("The general ledger has no dated lines yet.", code="no_ledger")
        years = sorted({int(m[:4]) for m in led.months})
        if year is None:
            year = years[-1]
            if len(years) > 1 and sum(1 for m in led.months if m.startswith(f"{year}-")) < MIN_MONTHS:
                year = years[-2]
        if year not in years:
            raise Invalid(f"The general ledger has no lines in {year}.", code="no_year")
        out = review(led, year)
        return {**out, "years": years, "currency": workspace.get("base_currency"), "company": workspace.get("name"),
                "provenance": self.engine.overview._provenance(meta),
                "ledger": {"name": meta["ledger"]["name"], "first_date": led.first_date, "last_date": led.last_date}}


def _roles(led: Ledger) -> Any:
    """``led.role_of`` once per account instead of once per line: the suggestion reads the account's name."""
    seen: dict[str, str] = {}

    def role(ln: dict[str, Any]) -> tuple[str, str]:
        key = account_key(ln["account_code"], ln["account"])
        if key not in seen:
            seen[key] = led.role_of(ln)
        return key, seen[key]
    return role


def review(led: Ledger, year: int) -> dict[str, Any]:
    """The cards for one calendar year of a ledger. Pure: the same ledger and year give the same cards."""
    role_of = _roles(led)
    months = [m for m in led.months if m.startswith(f"{year}-")]
    before = [f"{year - 1}-{m[5:]}" for m in months]
    comparable = bool(before) and all(m in led.months for m in before)
    first, last = f"{year}-01-01", f"{year}-12-31"
    flow = lambda name, ms: sum(led.value(name, m) or 0.0 for m in ms)  # noqa: E731

    # one pass over the year's lines: what each card counts and what only the lines can say
    n_lines = 0
    by_role: Counter[str] = Counter()
    entries: set[str] = set()
    accounts: set[str] = set()
    per_day: Counter[str] = Counter()
    entry_debit: dict[str, float] = defaultdict(float)
    entry_date: dict[str, str] = {}
    cost_by_account: dict[str, float] = defaultdict(float)
    cost_before: dict[str, float] = defaultdict(float)
    account_name: dict[str, str] = {}
    customer: dict[str, float] = defaultdict(float)
    spelling: dict[str, Counter[str]] = defaultdict(Counter)
    revenue_named = 0
    cash_moved = 0.0
    prior_first, prior_last = (f"{before[0]}-01", f"{before[-1]}-31") if comparable else ("", "")
    for ln in led.lines:
        d = ln["date"]
        if comparable and prior_first <= d <= prior_last:
            key, role = role_of(ln)
            if role in COST_ROLES:
                cost_before[key] += ln["debit"] - ln["credit"]
            continue
        if not first <= d <= last:
            continue
        key, role = role_of(ln)
        n_lines += 1
        by_role[role] += 1
        entries.add(ln["entry"])
        accounts.add(key)
        per_day[d] += 1
        entry_debit[ln["entry"]] += ln["debit"]
        entry_date.setdefault(ln["entry"], d)
        amount = ln["debit"] - ln["credit"]
        if role in COST_ROLES:
            cost_by_account[key] += amount
            account_name.setdefault(key, ln["account"] or led.names.get(key, key))
        elif role == "revenue":
            party = (ln.get("party") or "").strip()
            if party:
                revenue_named += 1
                customer[norm(party)] += -amount
                spelling[norm(party)][party] += 1
        elif role == "cash":
            cash_moved += amount

    cards: list[dict[str, Any]] = []
    left_out: list[dict[str, str]] = []

    # -- revenue, and the month it peaked in ---------------------------------------------------------------------
    revenue = flow("revenue", months)
    by_month = [{"month": m, "amount": _r(led.value("revenue", m) or 0.0)} for m in months]
    if revenue > 0.005:
        prior = flow("revenue", before) if comparable else None
        cards.append({"id": "revenue", "total": _r(revenue), "months": by_month, "previous": _r(prior),
                      "change": _change(revenue, prior), "lines": by_role["revenue"]})
        earning = [b for b in by_month if (b["amount"] or 0) > 0.005]
        if len(earning) >= MIN_MONTHS:
            best = max(earning, key=lambda b: b["amount"])
            quiet = min(earning, key=lambda b: b["amount"])
            cards.append({"id": "best_month", "months": by_month,
                          "best": {**best, "share": _share(best["amount"], revenue)}, "quietest": quiet,
                          "ratio": _r(best["amount"] / quiet["amount"], 1) if quiet["amount"] > 0.005 else None,
                          "lines": by_role["revenue"]})
        else:
            left_out.append({"id": "best_month", "reason": "few_months"})
    else:
        left_out += [{"id": "revenue", "reason": "no_revenue"}, {"id": "best_month", "reason": "no_revenue"}]

    # -- profit -----------------------------------------------------------------------------------------------------
    costs = sum(flow(r, months) for r in COST_ROLES)
    pl_lines = sum(by_role[r] for r in PL_ROLES)
    if pl_lines:
        net = flow("net_profit", months)
        margin = net / revenue if revenue > 0.005 else None
        prior_margin = None
        if comparable and (rev0 := flow("revenue", before)) > 0.005:
            prior_margin = flow("net_profit", before) / rev0
        cards.append({"id": "profit", "net_profit": _r(net), "revenue": _r(revenue), "costs": _r(costs),
                      "margin": _r(margin, 4), "previous_margin": _r(prior_margin, 4),
                      "margin_change": _r(margin - prior_margin, 4) if margin is not None and prior_margin is not None else None,
                      "lines": pl_lines})
    else:
        left_out.append({"id": "profit", "reason": "no_profit_and_loss"})

    # -- customers --------------------------------------------------------------------------------------------------
    if revenue <= 0.005:
        left_out.append({"id": "customers", "reason": "no_revenue"})
    elif not by_role["revenue"] or revenue_named / by_role["revenue"] < NAMED_SHARE:
        left_out.append({"id": "customers", "reason": "customers_not_named"})
    else:
        ranked = sorted(((k, v) for k, v in customer.items() if v > 0.005), key=lambda kv: -kv[1])
        cards.append({"id": "customers", "count": len(ranked),
                      "top": [{"name": spelling[k].most_common(1)[0][0], "amount": _r(v), "share": _share(v, revenue)}
                              for k, v in ranked[:3]],
                      "top5_share": _share(sum(v for _, v in ranked[:5]), revenue), "lines": revenue_named})

    # -- how long customers took to pay --------------------------------------------------------------------------
    paid = _days_to_pay(led, role_of, first, last)
    if paid["settled"] > 0.005:
        cards.append({"id": "collection", **{k: paid[k] for k in ("days", "settled", "receipts", "slowest", "fastest", "lines")}})
    else:
        left_out.append({"id": "collection", "reason": "no_receipts"})

    # -- costs ------------------------------------------------------------------------------------------------------
    cost_lines = sum(by_role[r] for r in COST_ROLES)
    ranked_costs = sorted(((k, v) for k, v in cost_by_account.items() if v > 0.005), key=lambda kv: -kv[1])
    if costs > 0.005 and ranked_costs:
        cards.append({"id": "costs", "total": _r(costs), "accounts": len(ranked_costs),
                      "top": [{"account": led.names.get(k, k), "name": account_name[k], "amount": _r(v), "share": _share(v, costs),
                               "change": _change(v, cost_before.get(k)) if comparable else None} for k, v in ranked_costs[:3]],
                      "lines": cost_lines})
    else:
        left_out.append({"id": "costs", "reason": "no_costs"})

    # -- cash -------------------------------------------------------------------------------------------------------
    if by_role["cash"]:
        run = cash_runway(led, months[-1])
        closing = led.value("cash", months[-1]) or 0.0
        cards.append({"id": "cash", "closing": _r(closing), "opening": _r(closing - cash_moved), "change": _r(cash_moved),
                      "burning": run["burning"], "months_left": run["months_left"], "runs_out": run["runs_out"],
                      "burn": run["burn"], "window": run["window"], "as_of": months[-1], "lines": by_role["cash"]})
    else:
        left_out.append({"id": "cash", "reason": "no_bank_account"})

    # -- the books themselves ---------------------------------------------------------------------------------------
    day, on_day = per_day.most_common(1)[0] if per_day else (None, 0)
    largest = max(entry_debit.items(), key=lambda kv: kv[1], default=None)
    cards.append({"id": "books", "entries": len(entries), "accounts": len(accounts), "lines": n_lines,
                  "busiest_day": {"date": day, "lines": on_day} if day else None,
                  "largest_entry": {"entry": largest[0], "date": entry_date[largest[0]], "amount": _r(largest[1])}
                  if largest and largest[1] > 0.005 else None,
                  "balanced": led.balance_check()["balanced"]})

    return {"year": year, "months": months, "complete": len(months) == 12, "compared_with": before if comparable else None,
            "lines": n_lines, "cards": cards, "left_out": left_out}


def _days_to_pay(led: Ledger, role_of: Any, first: str, last: str) -> dict[str, Any]:
    """Days between a customer's invoice and the receipt that settled it, weighted by the amount settled, for
    receipts dated in the year. Receipts are set against the customer's oldest open invoices first, as on the
    receivables page; a receipt with no invoice before it (a prepayment) settles nothing and is not counted."""
    ordinal: dict[str, int] = {}

    def day(d: str) -> int:
        if d not in ordinal:
            ordinal[d] = date.fromisoformat(d).toordinal()
        return ordinal[d]

    docs: dict[str, list[list[Any]]] = defaultdict(list)     # party -> [[date, remaining]]
    at: dict[str, int] = defaultdict(int)                     # party -> the first document still open
    weighted: dict[str, float] = defaultdict(float)
    settled: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    receipts = lines = 0
    owed = [ln for ln in led.lines if ln["date"] <= last and role_of(ln)[1] == "receivables"]
    for ln in sorted(owed, key=lambda x: (x["date"], x.get("row") or 0)):
        in_year = ln["date"] >= first
        lines += in_year
        raw = (ln.get("party") or "").strip()
        party = norm(raw) if raw else ""
        if raw:
            names.setdefault(party, raw)
        if ln["debit"] > 0:
            docs[party].append([ln["date"], ln["debit"]])
        left = ln["credit"]
        if left <= 0:
            continue
        queue, counted = docs[party], False
        while left > 0.005 and at[party] < len(queue):
            doc = queue[at[party]]
            take = min(doc[1], left)
            doc[1] -= take
            left -= take
            if in_year:
                weighted[party] += take * max(0, day(ln["date"]) - day(doc[0]))
                settled[party] += take
                counted = True
            if doc[1] <= 0.005:
                at[party] += 1
        receipts += counted
    total = sum(settled.values())
    named = [(p, weighted[p] / settled[p], settled[p]) for p in settled if p and settled[p] > 0.005
             and settled[p] >= SLOW_MIN_SHARE * total]
    pick = lambda row: {"name": names[row[0]], "days": round(row[1]), "amount": _r(row[2])}  # noqa: E731
    slowest = max(named, key=lambda r: r[1], default=None)
    fastest = min(named, key=lambda r: r[1], default=None)
    return {"days": round(sum(weighted.values()) / total) if total > 0.005 else None, "settled": _r(total),
            "receipts": receipts, "lines": lines,
            "slowest": pick(slowest) if slowest and len(named) > 1 else None,
            "fastest": pick(fastest) if fastest and len(named) > 1 and fastest[0] != slowest[0] else None}
