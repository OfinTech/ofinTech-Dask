// Turns the year-in-review figures (engine: analysis/review.py) into the words and pictures on each card.
//
// Two switches decide what a card gives away, and both start on: amounts are hidden, so a card carries shares,
// growth and days rather than money; and names are hidden, so a customer is "the largest customer" rather than
// who they are. A card is then safe to post as it comes. Whoever owns the figures can turn either off.
//
// Every sentence here goes through tr(), so the four interface languages are checked by scripts/i18n.mjs.

import { dir, tr } from "./i18n";
import { fmtFixed, fmtNumber, formatLocale } from "./format";
import type { CardSpec, CardTheme } from "./reviewDraw";

export type Review = {
  year: number; years: number[]; months: string[]; complete: boolean; compared_with: string[] | null;
  lines: number; currency?: string | null; company?: string | null;
  cards: any[]; left_out: { id: string; reason: string }[];
  provenance?: { kind: string };
};
export type Privacy = { hideAmounts: boolean; hideNames: boolean };

const THEME: Record<string, CardTheme> = {
  cover: "navy", revenue: "blue", best_month: "paper", profit: "navy", customers: "sky", collection: "blue",
  costs: "paper", cash: "navy", books: "sky",
};

function monthName(m: string, style: "long" | "short" = "long"): string {
  return new Intl.DateTimeFormat(formatLocale(), { month: style }).format(new Date(`${m}-01T00:00:00`));
}
function dayName(d: string): string {
  return new Intl.DateTimeFormat(formatLocale(), { day: "numeric", month: "long" }).format(new Date(`${d}T00:00:00`));
}
function pct(v: number, digits = 0): string {
  return new Intl.NumberFormat(formatLocale(), { style: "percent", maximumFractionDigits: digits }).format(v);
}
function signedPct(v: number): string {
  return new Intl.NumberFormat(formatLocale(), { style: "percent", maximumFractionDigits: Math.abs(v) < 0.1 ? 1 : 0, signDisplay: "always" }).format(v);
}
function whole(v: number): string {
  return fmtNumber(v, 0);
}
function compact(v: number): string {
  return new Intl.NumberFormat(formatLocale(), { notation: "compact", maximumFractionDigits: 1 }).format(v);
}
/** Keeps a figure or a name in one piece inside a sentence of the other direction (Unicode first-strong isolate):
 *  without it "96K · 73%" or a Latin company name is taken apart and reordered in an Arabic line. */
function iso(s: string): string {
  return `\u2068${s}\u2069`;
}

/** The reason a card is missing, in words. */
export function leftOutReason(id: string, reason: string): string {
  switch (`${id}:${reason}`) {
    case "best_month:few_months": return tr("Best month needs at least three months of revenue.");
    case "customers:customers_not_named": return tr("Customers are not ranked because fewer than half of the revenue lines name a customer.");
    case "collection:no_receipts": return tr("Getting paid is not shown because no customer receipts were found in the year.");
    case "costs:no_costs": return tr("Costs are not shown because the ledger has no cost lines in the year.");
    case "cash:no_bank_account": return tr("Cash is not shown because no account has the bank role.");
    case "profit:no_profit_and_loss": return tr("Profit is not shown because the ledger has no income or cost lines in the year.");
    default: return reason === "no_revenue" ? tr("Some cards are not shown because the ledger has no revenue in the year.") : "";
  }
}

export function cardSpecs(r: Review, privacy: Privacy): CardSpec[] {
  const { hideAmounts, hideNames } = privacy;
  const cur = r.currency || undefined;
  // A large amount is the figure and then the currency's code as its unit ("1.7M" "SAR"): a currency symbol inside a
  // compact figure reads differently in every locale, and badly in a right-to-left one.
  const money = (v: number) => (cur ? `${iso(compact(v))} ${iso(cur)}` : compact(v));
  const full = (v: number) => (cur ? `${iso(fmtFixed(v))} ${iso(cur)}` : iso(fmtFixed(v)));   // to the cent, as the statements show it
  const named = (name: string) => iso(name);
  const company = hideNames ? tr("Our year") : (r.company || tr("Our year"));
  const year = String(r.year);
  const last = String(r.year - 1);
  const n = r.months.length;
  const period = r.complete || !n ? year
    : tr("{from} to {to} {year}", { from: monthName(r.months[0], "short"), to: monthName(r.months[n - 1], "short"), year });
  const base = (id: string, lines: number) => ({
    id, theme: THEME[id] || "paper", dir: dir(), company, period, source: tr("From {n} ledger lines", { n: whole(lines) }),
  });
  const monthBars = (months: { month: string; amount: number }[], mark?: number) => ({
    values: months.map((m) => m.amount), labels: months.map((m) => String(Number(m.month.slice(5)))), mark,
  });
  const out: CardSpec[] = [];
  const done = (c: Omit<CardSpec, "alt">) => {
    out.push({ ...c, alt: [c.title, `${c.hero}${c.heroUnit ? ` ${c.heroUnit}` : ""}`, c.line, c.note, ...(c.facts || []),
      ...(c.rows || []).map((x) => `${x.label}: ${x.value}`), c.source].filter(Boolean).join(". ").replace(/[\u2068\u2069]/g, "") });
  };

  const find = (id: string) => r.cards.find((c) => c.id === id);
  const inside: string[] = [];
  if (find("best_month")) inside.push(`${tr("Best month")}: ${monthName(find("best_month").best.month)}`);
  if (find("collection")) inside.push(`${tr("Getting paid")}: ${whole(find("collection").days)} ${tr("days")}`);
  if (find("books")) inside.push(tr("{entries} entries across {accounts} accounts", { entries: whole(find("books").entries), accounts: whole(find("books").accounts) }));
  done({ ...base("cover", r.lines), title: tr("Year in review"), hero: year, line: r.company && !hideNames ? r.company : tr("The year in figures"),
    note: tr("{n} months of figures, each one traced to the ledger", { n }), facts: inside });

  for (const c of r.cards) {
    switch (c.id) {
      case "revenue": {
        const compared = c.change !== null && c.change !== undefined;
        const rose = c.months.slice(1).filter((m: any, i: number) => m.amount > c.months[i].amount).length;
        const against = !compared ? tr("in revenue over {n} months", { n })
          : c.change >= 0
            ? (r.complete ? tr("{pct} more than in {year}", { pct: pct(c.change), year: last }) : tr("{pct} more than the same months of {year}", { pct: pct(c.change), year: last }))
            : (r.complete ? tr("{pct} less than in {year}", { pct: pct(-c.change), year: last }) : tr("{pct} less than the same months of {year}", { pct: pct(-c.change), year: last }));
        done({ ...base("revenue", c.lines), title: tr("Revenue"),
          ...(hideAmounts
            ? (compared
              ? { hero: signedPct(c.change), line: r.complete ? tr("revenue against {year}", { year: last }) : tr("revenue against the same months of {year}", { year: last }) }
              : { hero: `${rose}/${Math.max(c.months.length - 1, 1)}`, line: tr("months where revenue rose on the month before") })
            : { hero: compact(c.total), heroUnit: cur, line: against }),
          bars: monthBars(c.months) });
        break;
      }
      case "best_month": {
        const i = c.months.findIndex((m: any) => m.month === c.best.month);
        done({ ...base("best_month", c.lines), title: tr("Best month"), hero: monthName(c.best.month),
          line: hideAmounts ? tr("{pct} of the year's revenue came in this one month", { pct: pct(c.best.share) })
            : tr("{amount}, {pct} of the year's revenue", { amount: full(c.best.amount), pct: pct(c.best.share) }),
          note: c.ratio ? tr("{x} times the quietest month, {month}", { x: fmtNumber(c.ratio, 1), month: monthName(c.quietest.month) }) : undefined,
          bars: monthBars(c.months, i) });
        break;
      }
      case "profit": {
        if (c.margin === null || c.margin === undefined) {
          if (hideAmounts) break;                       // no revenue to take a margin on, and the amount is hidden
          done({ ...base("profit", c.lines), title: tr("Profit"), hero: compact(c.net_profit), heroUnit: cur,
            line: c.net_profit >= 0 ? tr("net profit for the year") : tr("net loss for the year") });
          break;
        }
        const profit = c.net_profit >= 0;
        const pts = c.margin_change === null || c.margin_change === undefined ? null : c.margin_change * 100;
        done({ ...base("profit", c.lines), title: tr("Profit"),
          hero: hideAmounts ? pct(c.margin, 1) : compact(c.net_profit), heroUnit: hideAmounts ? undefined : cur,
          line: hideAmounts ? (profit ? tr("net profit margin") : tr("net margin: the year closed at a loss"))
            : (profit ? tr("net profit, a margin of {pct}", { pct: pct(c.margin, 1) }) : tr("net loss for the year")),
          note: pts === null ? undefined
            : pts >= 0 ? tr("{pts} points better than {year}", { pts: fmtNumber(pts, 1), year: last })
              : tr("{pts} points lower than {year}", { pts: fmtNumber(-pts, 1), year: last }),
          split: profit && c.revenue > 0 ? { share: 1 - c.margin, start: tr("Costs {pct}", { pct: pct(1 - c.margin, 1) }), end: tr("Kept {pct}", { pct: pct(c.margin, 1) }) } : undefined });
        break;
      }
      case "customers": {
        const top = c.top[0];
        const ranks = [tr("Largest customer"), tr("Second largest"), tr("Third largest")];
        done({ ...base("customers", c.lines), title: tr("Customers"), hero: pct(top.share),
          line: hideNames ? tr("of revenue came from one customer") : tr("of revenue came from {name}", { name: named(top.name) }),
          note: c.count >= 5 ? tr("{n} customers; the five largest brought {pct}", { n: whole(c.count), pct: pct(c.top5_share) })
            : tr("{n} customers in the year", { n: whole(c.count) }),
          rows: c.top.map((t: any, i: number) => ({ label: hideNames ? ranks[i] : t.name,
            value: hideAmounts ? pct(t.share) : `${money(t.amount)} · ${iso(pct(t.share))}`, share: t.share })) });
        break;
      }
      case "collection": {
        const facts: string[] = [];
        if (c.slowest) facts.push(hideNames ? tr("The slowest customer took {days} days", { days: whole(c.slowest.days) })
          : tr("Slowest: {name}, {days} days", { name: named(c.slowest.name), days: whole(c.slowest.days) }));
        if (c.fastest) facts.push(hideNames ? tr("The fastest paid in {days} days", { days: whole(c.fastest.days) })
          : tr("Fastest: {name}, {days} days", { name: named(c.fastest.name), days: whole(c.fastest.days) }));
        facts.push(hideAmounts ? tr("{n} receipts in the year", { n: whole(c.receipts) })
          : tr("{amount} collected in {n} receipts", { amount: full(c.settled), n: whole(c.receipts) }));
        done({ ...base("collection", c.lines), title: tr("Getting paid"), hero: whole(c.days), heroUnit: tr("days"),
          line: tr("from invoice to money in the bank, on average"), facts });
        break;
      }
      case "costs": {
        const top = c.top[0];
        const moved = top.change === null || top.change === undefined ? null : top.change;
        done({ ...base("costs", c.lines), title: tr("Costs"), hero: pct(top.share),
          line: tr("of all costs went on {name}", { name: named(top.name) }),
          note: moved === null ? tr("{n} cost accounts in the year", { n: whole(c.accounts) })
            : moved >= 0 ? tr("{name} grew {pct} on {year}", { name: named(top.name), pct: pct(moved), year: last })
              : tr("{name} fell {pct} on {year}", { name: named(top.name), pct: pct(-moved), year: last }),
          rows: c.top.map((t: any) => ({ label: t.name, value: hideAmounts ? pct(t.share) : `${money(t.amount)} · ${iso(pct(t.share))}`, share: t.share })) });
        break;
      }
      case "cash": {
        const end = monthName(c.as_of);
        const facts = [c.burning && c.runs_out
          ? tr("At the current rate the cash lasts until {month}", { month: `${monthName(c.runs_out)} ${c.runs_out.slice(0, 4)}` })
          : tr("Over the last {n} months the business took in more cash than it spent", { n: c.window.length })];
        if (!hideAmounts) {
          done({ ...base("cash", c.lines), title: tr("Cash"), hero: compact(c.closing), heroUnit: cur, line: tr("in the bank at the end of {month}", { month: end }),
            note: c.change >= 0 ? tr("{amount} more than at the start of the year", { amount: full(c.change) })
              : tr("{amount} less than at the start of the year", { amount: full(-c.change) }), facts });
        } else if (c.burning && c.months_left !== null) {
          done({ ...base("cash", c.lines), title: tr("Cash"), hero: fmtNumber(c.months_left, 1), heroUnit: tr("months"),
            line: tr("of cash left at the current rate of spending"), facts });
        } else if (c.opening > 0) {
          done({ ...base("cash", c.lines), title: tr("Cash"), hero: signedPct(c.closing / c.opening - 1),
            line: tr("cash at the end of {month} against the start of the year", { month: end }), facts });
        } else {
          done({ ...base("cash", c.lines), title: tr("Cash"), hero: c.change >= 0 ? tr("Up") : tr("Down"), line: tr("cash over the year"), facts });
        }
        break;
      }
      case "books": {
        const facts = [tr("{entries} entries across {accounts} accounts", { entries: whole(c.entries), accounts: whole(c.accounts) })];
        if (c.busiest_day) facts.push(tr("Busiest day: {date}, {n} lines", { date: dayName(c.busiest_day.date), n: whole(c.busiest_day.lines) }));
        if (c.largest_entry && !hideAmounts) facts.push(tr("Largest entry: {amount}", { amount: full(c.largest_entry.amount) }));
        if (c.balanced) facts.push(tr("Debits equal credits"));
        done({ ...base("books", c.lines), title: tr("The books"), hero: whole(c.lines),
          line: tr("ledger lines behind every figure in this review"), facts });
        break;
      }
    }
  }
  return out;
}
