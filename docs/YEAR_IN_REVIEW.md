# Year in review

A company's year as nine cards a person can save and post: a cover, revenue, the best month, profit, the largest
customers, how long customers took to pay, the largest costs, cash, and the books themselves. It is under **Year
in review** in every view, and it is read-only (`GET /api/w/{ws}/review?year=YYYY`, viewer role).

## Every figure is the ledger's

Nothing on a card is estimated and no model is asked. Each figure is worked out from the general ledger's own
lines (`engine/desk_engine/analysis/review.py`), with the same measures the statements and the overview use, so a
card cannot disagree with a statement — a test holds revenue, net profit and cash to the statements page. The
footer of each card says how many ledger lines its figure came from.

| Card | What it is | Left out when |
|---|---|---|
| Revenue | The year's revenue by month, and its growth on the year before | there is no revenue in the year |
| Best month | The month with the most revenue, its share of the year, and how many times the quietest month it was | fewer than three months have revenue |
| Profit | Net profit and the net margin, and the margin's change on the year before | the year has no income or cost lines |
| Customers | The three largest customers by revenue and the share of the five largest | fewer than half of the revenue lines name a customer |
| Getting paid | Days from a customer's invoice to the receipt that settled it, weighted by amount; the slowest and fastest customer | no receipt was found in the year |
| Costs | The three largest cost accounts, their share of all costs and their change on the year before | the year has no cost lines |
| Cash | Cash at the end of the year, its change over the year, and how long it lasts at the current rate | no account has the bank role |
| The books | Entries, accounts and lines in the year, the busiest day, and whether debits equal credits | never |

A card the ledger cannot support is left out and the page says why, rather than being filled with something
plausible.

**The year before.** A comparison is made only over the same months of the previous year, and only when the ledger
holds every one of them: January to October is set against January to October. Without those months the card
shows no comparison at all.

**Getting paid.** Receipts are set against each customer's oldest open invoices first, as on the receivables page.
A customer is named slowest or fastest only on at least 1% of what was settled in the year. Receivable lines that
name no customer are allocated together, so on a ledger without customer names the average is an approximation of
the whole book and no customer is named.

**Which year.** The latest year in the ledger; if that year has fewer than three months and an earlier one exists,
the earlier one is shown first. The page offers every year the ledger has.

## What a card gives away

Two switches decide, and both start **on**:

- **Hide amounts** — a card carries shares, growth, days and counts, never money.
- **Hide names** — the company is "Our year" and a customer is "the largest customer". Cost account names stay:
  they are the company's own chart, not a third party.

So a card is safe to post as it comes. Whoever owns the figures can turn either off.

When the ledger's account roles are not all confirmed, or the ledger does not balance, the page says so above the
cards and links to the ledger's validation page: the figures are then only as good as the suggested roles.

## The picture

Cards are drawn on a canvas at 1080 × 1350 (`ui/src/lib/reviewDraw.ts`), in the interface's own fonts and
language, right to left in Arabic. What is saved is the canvas itself, so the image is exactly what was on the
screen; nothing is sent anywhere to make it. **Save image** downloads a PNG, **Save all** downloads the set in
order, and where the browser can share files (phones, mostly) **Share image** opens the share sheet.

## Not done

- No card is produced for a fiscal year that is not the calendar year.
- The assistant has no tool for the review; it answers the same questions from the statements.
- Sending the cards to a customer or a list, and a firm's own branding on them, are not part of this.
