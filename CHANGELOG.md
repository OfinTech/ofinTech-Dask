# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/); database
migrations are applied automatically on start-up and are never rewritten once released.

## Unreleased

### Added

- **Year in review: the company's year as cards made to be shared.** A new **Year in review** page turns the
  general ledger's year into nine cards — a cover, revenue, the best month, profit, the largest customers, how
  long customers took to pay, the largest costs, cash, and the books themselves — each drawn at 1080 × 1350 and
  saved as a PNG (or shared, where the browser can share files). Every figure is worked out from the ledger's own
  lines with the measures the statements use, and each card says how many ledger lines it came from; nothing is
  estimated and no model is asked. A card the ledger cannot support (no customer named on the revenue lines, no
  bank account) is left out with the reason given. The year before is compared only over the same months, and
  only when the ledger holds all of them. **Amounts and names are hidden until the person chooses to show
  them**, so a card as it comes carries shares, growth and days, and no customer's name. English, Arabic (right
  to left), Spanish and French. `docs/YEAR_IN_REVIEW.md`. Checked: 16 engine tests on a company invented for the
  file, every figure worked out by hand and three of them held to the statements endpoint; the browser smoke
  test opens the page, reads each card's text alternative, checks a card is painted and saves two as PNG (local
  run of 4 December 2026 against a build of this branch; the cards were also looked at in English and Arabic,
  with and without amounts). Not done: fiscal years that are not the calendar year, an assistant tool, sending
  the cards anywhere.

- **A customer address book, so the Desk can chase an overdue invoice.** The accountant saves each customer's
  e-mail or WhatsApp number under a new **Customers** page, keyed to the party name exactly as it appears in the
  ledger, with a consent flag (the customer agreed to be contacted). The assistant reads it through a new
  read-only `customer_contacts` tool to address a reminder — the invoice numbers and amounts always come from the
  receivables report, never the model, and no figure is stored with the contact. A new workflow template,
  **Weekly reminders to overdue customers**, draws it together: every Monday it writes a polite reminder in each
  customer's language for customers who have a saved e-mail and consent, quoting the invoices, amounts and due
  dates from the ledger, and lists the ones it skipped. A reviewer sees every message and its recipient and
  approves; only then are they sent by e-mail, and the team is told what went out. Table `customer_contacts` (migration 25), routes under `/api/w/{ws}/contacts`, the page in
  English, Arabic, Spanish and French. Sending a reminder over WhatsApp to a customer is not wired yet (it needs
  a Meta-approved template and a customer-send tool); the number is stored now, and e-mail works today through
  the template and a connected Gmail. Connecting the business's own WhatsApp Business account is unchanged
  (Connections, on the Team Server).
- **Three things a customer asked for, 1 Dec 2026.**
  - *Arabic in the assistant read left-to-right.* The page's direction is set from the interface language
    (`i18n.ts`), so a person on the English interface who asked in Arabic got an answer laid out LTR — and a
    finance answer that starts with a figure put the number first and the Arabic after it, which reads backwards.
    Every block the answer renderer emits (paragraph, heading, list item, quote, table cell) and the person's own
    message bubble now carry `dir="auto"`, so each one takes its direction from its first strong character,
    regardless of the interface language: a block that opens with digits or Latin stays LTR, one that opens with
    Arabic becomes RTL and aligns to its start edge.
  - *The balance sheet now shows the accounting identity.* A new **Total liabilities and equity** line is drawn
    right after equity, on the Statements page and in the assistant's balance-sheet table, so a reader sees it tie
    to **Total assets** at a glance (assets = liabilities + equity). Computed once in `analysis/statements.py`
    (`total_liabilities_equity`) and read by both. Note: equity is still derived as assets less liabilities, so the
    line ties by construction; computing equity from the equity accounts, to make the tie a real control, is a
    separate change left to the owner's decision.
  - *The Overview "Expenses" tile was renamed* to **Total expenses (incl. cost of sales)**, and its explanation now
    leads with cost of sales, because the figure is every cost line including cost of sales and the old label did
    not say so. In English, Arabic, Spanish and French.
- **Answers from Oracle OCI Generative AI are streamed, and correct answers lose a false warning.** Two things
  seen on 30 Nov 2026 with the second model on OCI in production, fifteen questions on workspace SDF checked
  against the engine's own tables. First, every answer arrived whole after 10 to 15 seconds of an empty screen:
  the OCI provider now streams (`isStream: true`), read in the event shape captured from the dedicated endpoint
  that day, text and tool calls alike, with the token counts at the end; a stream that ends without a finish
  reason or carries a piece that cannot be read is not used. Second, 3 of the 15 correct answers were shown "a
  calculation in this answer used figures that were read nowhere": the model had given the calculator a quarter's
  total, the change in working capital or a loan repaid, each one step along a single row of a table it had been
  shown. Such a figure (the total of a run of one row, or the difference of two of its figures) now has a source.
  Kept to one row and to the figures' own rounding: figures from different rows are not added up, a figure a cent
  out is still caught, and a figure of the user's added to a tool's is not accepted, because a what-if with its
  sign reversed is exactly that sum (the third of the three answers, a payroll correction, keeps its warning).
- **Oracle OCI Generative AI, asked directly.** A model imported into OCI and served on a dedicated endpoint
  could only be reached through a proxy that signs requests, because OCI does not take an API key the way the
  other providers do: on 29 Nov 2026 an OCI Generative AI API key sent as a bearer token was answered 404 by a
  dedicated endpoint in me-riyadh-1, even with an IAM policy naming it, while a signed request was answered. The
  new provider signs each request with the user's OCI API signing key (HTTP Signature, rsa-sha256, as the OCI
  SDKs do) and speaks OCI's `GENERIC` chat format, tool calls both ways. An endpoint OCID is asked as a
  dedicated endpoint, anything else as an on-demand model. Thinking is off by default (`reasoningEffort: NONE`):
  on the same day a 150-token answer from an imported model spent 125 of them on reasoning. A model that refuses
  the setting is asked once more without it. The private key is stored encrypted and never shown again; the
  OCIDs and fingerprint are checked when they are entered, and so is the key. In English, Arabic, Spanish and French. `docs/OCI.md`.
- **A workflow can repeat steps over a list, and run steps at the same time.** A workflow was one line of steps,
  each run once, so doing the same thing for every overdue invoice meant one step per invoice, written by hand
  for a list nobody knows in advance. Two steps are new, and both own the steps right after them. **Repeat**
  (`loop`) runs them once for each item of a list — a tool's rows, an event's data, or a JSON list the assistant
  wrote — with the item as `{{loop.item}}`. **At the same time** (`parallel`) runs tool, file and notify steps
  together instead of one after another. Neither is a way round an approval: a tool that writes inside a loop
  waits for a person at every item, and one that needs an approval is refused beside other steps. A loop keeps
  its place in the run's row, so a run that waits inside one — or an engine that is stopped and started again —
  carries on with the next item. One loop runs at most 1,000 steps (items × the steps inside it), because a
  run's log and context are rewritten at every step: 1,000 steps of plain arithmetic cost 4.0 to 7.8 seconds of
  the engine's own bookkeeping on two cores (28 Nov 2026). A block cannot hold another block. In the run's
  timeline a step inside a loop says how many items it ran for. In English, Arabic, Spanish and French.
  `docs/WORKFLOWS.md`, "Blocks".
- **One way into file storage, with a gate in front of it.** The engine kept customers' files from five places,
  each writing to storage itself. Anything that had to be checked before a file is kept (a storage allowance, in
  an edition with plans) had to be remembered in each of them, and a new one could appear beside the ones
  checked: the documents kept in folders did exactly that. Now `Engine.keep` is the only thing that writes, it
  asks the functions in `Engine.storage_gates` first (workspace, bytes, and whether it is an upload or something
  the product built), and a test fails if anything else in the engine writes to storage. Every path that takes
  a file asks early as well, so a refusal leaves no row and no object behind. The list of gates is empty in this
  repository: nothing changes for an installation you run yourself. `docs/ARCHITECTURE.md`, "One way into file
  storage".
- **Files has folders, and a folder takes any document.** Files was one flat list of what the assistant built and
  the Excel and Word files it fills in. People keep more than that beside their books: the signed PDF, the
  bank's CSV, the scan of a contract. Folders can be created, renamed, moved and nested (eight deep), and a file
  is added into one or moved between them. Excel and Word files stay editable by the assistant as before; any
  other document (PDF, PowerPoint, CSV and text, the older Office formats, OpenDocument, pictures, e-mail files,
  up to 25 MB) is kept exactly as it arrived and opens by downloading it. Programs, scripts, web pages, archives
  and files with macros are refused, by name and by their first bytes when the name lies; a download is always
  an attachment. Deleting a folder never deletes what is in it: the contents move to the folder above, and a
  folder that is not empty waits for a confirmation. Files from before are at the top level. Migration 24
  (`file_folders`, `files.folder_id`), appended. In English, Arabic, Spanish and French. `docs/FILES.md` §5.
- **A Helm chart for the Team Server** (`deploy/helm/ofintech-desk`, contributed by cybe44oot in #44): one pod
  as uid 10001 with every capability dropped and a read-only root, one volume, a Service, an optional Ingress,
  a master key generated once or brought in an existing Secret (which GitOps tools need), and a `publicUrl` that
  must be https. CI lints it, renders it and checks that a missing or plain-http address is refused. Its README
  says what it has not had yet, a run on a real cluster by the maintainers, and what the proxy in front must
  allow: request bodies up to 260 MB and replies passed on as they arrive. The Ingress example for that is
  rendered in CI.
- **Thirteen weeks of cash by the direct method, from the assistant.** The forecast was by month, from a plan.
  Lenders and boards ask for cash week by week from what is actually owed and owing, and asked of a model that
  was a table of sums nobody could check. `analysis/weekly_cash.py` works it out from the general ledger and the
  read-only `weekly_cash_forecast` tool reports it: for each of thirteen weeks from a month end, receipts from
  open customer invoices (placed by that customer's own payment history where it has three settled invoices in
  the last year, by terms where it has not), payments of open supplier bills (the same way), standing payments
  found in the ledger (paid from the bank to the same account in each of the last three months for about the
  same amount, or every third month three times: rent, payroll, loan instalments, a quarterly tax) carried
  forward at the latest amount, the balance at the end of each week, and the first week it falls below zero or a
  floor. Every placed invoice, bill and standing payment names the entries it came from. It says what it
  assumed (terms of 30 days unless given, because the ledger carries no due date; overdue items in week 1) and
  what it leaves out (sales not yet invoiced, bills not yet received, payments with no pattern), with the
  monthly averages of the last three months for scale. With fewer than three months of ledger it gives receipts
  and bills by week and no balance, rather than one that leaves rent and payroll out. The built-in
  cash-flow-forecast skill starts from it; it is offered over MCP with the other analysis tools.
  `docs/FORECASTING.md` has the method.
- **A question on a timetable.** Workflows could already run the assistant on a schedule and send the result, but
  it took building one in the editor: a trigger, an assistant step, a notification, and a line of cron. The
  Workflows page now offers it as a card to fill in: one question about the books, how often (every working
  day, every Monday, the 1st of each month) and at what hour. It is saved switched off, as every template is, as
  a two-step workflow named after the question: the assistant answers it as of the day it runs, and the answer
  is sent to the person who asked, in the app and by e-mail when Gmail is connected. Nothing new runs
  underneath: it is the workflow engine as it was, so the timetable, the recipients and the steps can be changed
  in the editor afterwards. `POST /workflows/from-template` takes `question`, `every`, `hour` and `email` for
  this template and ignores them for the others. In English, Arabic, Spanish and French.
- **An outside assistant reads the scorecard, a KPI's history, the forecast and the state of the close over MCP.**
  The MCP endpoint offered the statement tools and the calculators, and not the KPI scorecard built on them: the
  tools of the "analysis" group were left out of what a key may read. `financial_kpis`, `kpi_detail`,
  `forecast_report` and `month_end_close` are read-only and are offered now. `prepare_month_end_close` is not: it
  opens a close and writes its proposals, and is refused by name. The server's instructions tell a client that
  the figures are computed by the product's own code and are to be reported as given, and `docs/MCP.md` lists
  what is exposed (it still named tools from before the statement tools existed). A test holds the exact list.

- **The month the cash runs out in, on the Overview page and from the assistant.** The scorecard gave months of
  cash; the question a founder asks is one step further: which month, and what a hire or money raised does to it.
  Left to a model that is a balance, an average and a division done in its head. `analysis/runway.py` works it out
  on the two measures the KPI already uses (`cash` and `burn`): cash at the month end, the average burn of the
  months up to it (three, as the KPI), the months left, and the month during which the balance reaches zero. The
  Overview page shows the four figures under the key figures, and the assistant's read-only `cash_runway` tool
  reports the same ones, with the burn of each recent month, for any month and for an average over one to twelve
  months. Given changes (a monthly cost or income added or removed, or one amount received or paid once) it
  reports the position as it stands, then with the changes, and how many months sooner or later the cash runs
  out. A company that is not burning cash gets no month and is told what comes in on average. Both say that
  this is the current rate carried forward and not a forecast. The page, the tool and KPI 28 give one number: a
  test holds them together.
- **Daftra as an accounting connection** (#71). Daftra joins QuickBooks, Zoho and Xero: the profit and loss by
  month, the balance sheet, invoices, purchase invoices, the chart of accounts and journal lines, read and never
  written. Every Daftra account has its own address, so Connections asks for it (`yourcompany.daftra.com`)
  before the sign-in; only `<name>.daftra.com` and `<name>.daftara.com` are accepted, so the token goes nowhere
  else. The OAuth app comes from `DESK_DAFTRA_CLIENT_ID` and `DESK_DAFTRA_CLIENT_SECRET`, or from Connections →
  OAuth apps. Built from Daftra's published API reference and tested on invented data: a real sign-in had not
  been made when this was written, because the sign-in page is not in that reference. Its path is therefore a
  setting, `DESK_DAFTRA_AUTHORIZE_URL`, which must stay on the account's own address. `docs/CONNECTORS.md`,
  "Daftra".
- **A file the product builds can go into a folder, and can name sources its caller read** (#64).
  `create_workbook` and `create_report` take an optional `folder_id`; without it the file is at the top level,
  as before. A new version never moves a file a person moved. `Files.create` and `Files.refresh` also take
  `evidence`: figures are then traced against results the caller read itself instead of against a conversation,
  and a file built that way and refreshed without new results shows its typed figures as having no source.
  `docs/FILES.md`.
- **Hooks an edition uses to change the Files page without patching it** (#65). `ui/src/lib/edition.ts`:
  `extendEdition` registers, once at start, the name of a rail entry in a given workspace and a component drawn
  above the folders. This repository registers nothing, so every page renders as before.

### Changed

- **English until a person chooses another language** (#67). The app and the website started in the browser's
  language, so a browser set to Arabic got an Arabic interface nobody had asked for, and the website wrote that
  guess into storage where it then looked like a choice. Both now start in English. The app keeps a language
  chosen in its menu or saved on the account; the website keeps one chosen with its switch, and `?lang=ar` asks
  for Arabic. An English interface also no longer writes months and digits in the browser's language on the
  close, statements, overview, oversight, ledger and workflow pages. `docs/LANGUAGES.md`.

### Fixed

- **Invoice extraction no longer checks its own work.** Given a photo of a Saudi simplified tax invoice (subtotal
  399.99, VAT 15% 60.00, total 459.99), the assistant wrote VAT 0.00 and total 399.99 and then "net + tax = total
  ✓" under them (production, 5 December 2026): the sum held because the tax had been set to make it hold. A new
  read-only tool, `check_invoice`, now holds the figures to the document's own text in code — amounts present,
  net + tax = total, VAT where the document names VAT or prints a rate (either "15%" or "%15"), the tax against
  that rate, an amount in the text that is the total plus the rate, line sums, and the date — and says
  **VERIFIED** or **NOT VERIFIED** with its reasons and what the text does hold. The *invoice-data-extraction*
  skill (1.1.0) tells the assistant to call it for every invoice, report its verdict as given, never write its
  own ✓, never set a figure to make the arithmetic work, and read the lines when the text holds them; it no
  longer says PDF text cannot be read. 12 tests on invented texts shaped like that OCR output; on the case
  itself the check returns NOT VERIFIED with tax 60.00 and total 459.99 found in the text. Not fixed here: the
  OCR still loses most of a crumpled photo's table, and a text-only model still cannot see the picture.

- **Odoo: four figures a real Odoo 19 got wrong.** The connector had only ever been run against a hand-written
  stand-in; run against Odoo 19.0 itself (Community, from source, with its demonstration books and added cases;
  local run of 2 December 2026, every figure checked against the posted journal items of the same database) it
  connected and read clean books exactly, and was wrong in four cases. (1) Odoo 19 has a new account type,
  `expense_other` — interest, income tax, exchange losses; the US, Spanish, Belgian and Polish charts use it —
  which the connector did not know and silently dropped: in that run expenses read 622.27 instead of 5,122.27
  and the balance sheet was out by the missing 4,500.00. It is now the *Other expenses* section, and a type the
  connector does not know is placed by its prefix instead of dropped. (2) An archived account with posted
  entries was left out of both statements (out by 321.00 in that run) and its ledger lines were classed as an
  asset with no code; accounts are now read with archived ones included. (3) With more than 500 invoices the
  pages were ordered by date alone, so Odoo returned some invoices twice and left others out: 1,213 invoices
  came back as 1,213 rows totalling 207,046.50 against Odoo's 207,036.00. The order now ends in the id. (4) An
  invoice in a foreign currency showed its value in the company's currency beside the invoice's currency code
  (EUR 2,000.00 as “EUR 2,500.00”); invoices and bills now carry their own amounts, as the QuickBooks and Xero
  connectors already do. After the change the same run agreed with Odoo on profit, balance sheet, invoices and
  ledger for both companies over JSON-2; over JSON-RPC, on the same server, the other-expenses, paging and
  archived-account cases were checked. Not run: Odoo Online, a real Odoo 17 or 18 server, books of more than a
  few thousand entries.

- **The 13-week forecast's closing balance is no longer quoted without what it leaves out.** Asked for the
  forecast on a trial company, a model gave the balance at the end of week 13 and the list of what is not in it,
  and dropped the monthly averages the tool gives for scale, which stood in a paragraph of their own further
  down. Without them the balance reads as what the bank will hold, when it counts only what is already invoiced,
  already billed or paid every month. `weekly_cash_forecast` now says that, and the averages, in the same
  paragraph as the closing balance; its description and the assistant's rule say the balance is never given
  without them. When no balance is given (fewer than three months of ledger) it still says what the weekly
  receipts and bills leave out, which it did not.

- **A model served behind an OpenAI-compatible address is no longer recorded as using no tokens.** Such a server
  (vLLM, Ollama, LM Studio, any custom endpoint) puts token counts in its stream only when the request asks for
  them. The engine asked the named cloud providers and did not ask these, because a server that does not know the
  field may refuse the request; so the model answered and every answer was recorded as zero tokens, on the Usage
  page and in the run. Every server is now asked, except Mistral's own API, which is left as it was. A server
  that refuses the field (a 422, or a 400 that names the field or speaks of an unknown one) is tried once more
  without it and not asked again while the engine runs; any other 400 is a permanent error and is not retried. Answers
  given before this change keep their zero: the counts were never sent, so they cannot be restored.

- **A client can no longer choose its own address, or lock another person out** (#66). Two findings from probing
  a local Team Server with invented accounts. *The address.* The server took `X-Forwarded-For` from any sender,
  and with that the first address in the header is the one the client writes: 40 sign-ins to 40 accounts from
  one address were refused 10 times by the per-address limit with no header and 0 times when each carried a
  forged one. The header is now read only from `DESK_TRUSTED_PROXIES` (loopback and private networks by
  default), and the client is the last address that is not such a proxy. **If your proxy or CDN reaches the
  server from a public address, name it in `DESK_TRUSTED_PROXIES`,** or every visitor will appear to come from
  the proxy and share one limit. The reference Caddy setup overwrote the header and was not open. *The lock-out.*
  Eight wrong passwords from anywhere refused the right password from the owner's own address for five minutes.
  The tight limit (8) now counts one account from one address, the account has a ceiling of 40 over every
  address, and the password step-up has its own counter. `docs/DEPLOYMENT.md`.
- **Arabic finance terms and spelling in the interface** (contributed by abdallahabdelkeremtmst565-hub in #68,
  for issue #16): sixteen strings, among them the days-outstanding KPIs and the wording for accruals.
- **The server image no longer fails to build on the day a dependency is released** (#70). lxml is asked for by
  python-docx with no upper bound, so every build took the newest; on 27 Nov 2026 lxml 6.2.0 was out before its
  arm64 wheel, pip fell back to compiling it, and the arm64 image job failed. lxml is now pinned, and the image
  installs from wheels only, so a missing wheel stops the build at once and names the package.

## 1.5.0 — 2026-11-24

### Added

- **What moved a month's profit, what was posted on an account and what an entry holds are read from the ledger,
  not worked out by the model.** On 24 Nov 2026, after the closed questions of the day before had been moved
  into code, three answers on the same invented company were still only half right. Asked what caused its one
  loss-making month, each model compared the month with an average it had worked out itself, a different one on
  each run, and named no account. Asked what zakat had been paid, one said the books held nothing while the
  entry was there. Asked for a credit note's amount before VAT, one gave the total with the VAT in it. Three
  read-only tools now return what the ledger holds. `profit_drivers` sets a month's profit and loss against the
  average of the months before it (six unless asked otherwise), the month before it or the same month a year
  earlier, line by line and account by account, each with its effect on net profit, says which baseline it used
  and which months it covers, and lists the months of the last twelve that made a loss; the effects add up to
  the change in net profit. `account_activity` gives one account between two months: its balance at the start
  and the end, total debits and credits, every line with the other accounts of its entry, and how much was paid
  from or received into the bank in the same entry. `ledger_entries` gives whole entries, by number or by words
  found in an entry's type, descriptions, parties or account names, and reads an invoice, bill or credit note
  with a sales-tax line as amount before tax, tax and total. An account or an entry written in one language is
  found when asked for in another (VAT, zakat, credit note, sales returns, rent, loan), the more specific meaning
  first, and only on whole words. An account that is not there gets the chart of accounts back and no figure;
  a month the ledger does not cover, or a baseline it does not hold, is refused. The rules send the model to
  them and tell it to say the books do not show something only after one of them found nothing.

- **A bank statement is reconciled in code, not by the model.** Asked to hold a statement against the books, the
  assistant had only the dataset query to work with. On 23 and 24 Nov 2026 one model took the statement's
  highest balance for its closing balance, and another ran sixteen queries and stopped without an answer. The
  new read-only tool `bank_reconciliation` takes a statement dataset and the general ledger's bank account for
  one month and returns the statement's closing balance (its last row, in row order), the ledger's, the
  difference, every movement in the ledger and not on the statement, every movement on the statement and not in
  the ledger, and how much of the difference those explain, with the unexplained remainder. Movements are matched
  on direction and amount to the cent: on the same date, then within three days, then on the amount alone within
  the month, and those last are listed for a second look. It finds the statement's columns by the names banks
  use in English, Arabic, Spanish and French, reads a signed amount column or money in and money out, and says
  so when the opening balances differ instead of spreading that over the month. It posts nothing, proposes no
  entry, carries no score and learns nothing from what the accountant then decides. The `bank-reconciliation`
  skill (now 1.1.0) sends the model to it first.
- **A what-if on profit applies the direction of each change itself.** Asked what October's net profit becomes
  once a rent that was never booked is booked and a bill entered twice is removed, one model added both amounts
  and one subtracted both; the second had just written, in words, which way each one goes. `calc_what_if` takes
  the profit as it stands and each change with its size and what it is (`cost_added`, `cost_removed`,
  `income_added`, `income_removed`), applies the signs, and with revenue gives the margin before and after.

- **Asked what it can do, the assistant reads the answer instead of recalling it.** A step of a conversation is
  sent only the tool groups it needs, so a model asked for its tools listed what it had been shown and filled in
  the rest: "53" on 24 Nov 2026, with adding a bank transfer, a deposit and a withdrawal among them, in a product
  that moves no money. `list_capabilities` returns what the registry holds for the workspace and the person
  asking: how many tools, in which groups, what each does, which run only after a person approves them, and that
  none pays or transfers. It is sent with every step, and the rules tell the model to answer from it and to name
  nothing that is not in it. As with every rule, that holds as far as the model follows it.

### Changed

- **A calculator's result is evidence only when what went into it has a source.** The figure check treated every
  calculator result as verified, so a model that multiplied a balance by a rate of its own choosing got a
  checked figure: "Zakat due" on 24 Nov 2026, on a base and a rate nobody had given it. For `calc_arithmetic`
  and `calc_what_if`, each number passed in must now appear in another tool's result, in the user's messages, in
  an approved memory or in an earlier sound calculation, or be a plain constant of arithmetic (whole numbers to
  12, 100, 365 and the like). If one does not, the result is not evidence: a figure in the answer that rests on
  it is marked "check before relying on", and the numbers that came from nowhere are stored with the answer as
  `unsourced_inputs` and shown under it. The financial calculators (NPV, loan schedules, depreciation), whose
  parameters a person chooses, are not held to this.
- **The same call again and again now ends the turn in an answer.** A repeated read was already served from its
  earlier result instead of being run again; that bounded the load and not the loop, and a model that asked the
  calculator for one figure fifteen times ended at the step limit with no answer. After two such repeats the
  next model call carries no tools and an instruction to answer from the results it has or to say what is
  missing. A model that still calls a tool it was not offered gets a result that says nothing was run, and a
  second such step stops the turn with an error that says why ("kept asking for the same result"), after six
  model calls instead of sixteen.
- **The rules on tax.** The assistant does not say whether a return or filing is correct, and does not work out
  the zakat, income tax or other tax due for a period on a base or a rate of its own choosing; it can state what
  the ledger shows (a tax account's balance, what was paid), and when the user gives both the base and the rate
  it can do that arithmetic, said to be arithmetic on their figures. This is a rule in the prompt, so it holds
  as far as the model follows it; the check on calculator inputs above is what holds when it does not.

### Fixed

- **An unusual amount is held against the months the ledger has, and says how many.** `ledger_anomalies` wrote
  "over the previous six months" under every unusual amount, also in a ledger with four or five months before
  the one asked about, where the average is over those. It now names the number it averaged.

- **Numbers a calculation was given without a source are shown under the answer they belong to, and no other.**
  The first day the check ran in the Desk (24 Nov 2026), two averages a model had worked out itself and handed to
  the calculator in its second answer were shown again under the third, fourth, fifth and sixth answers of the
  conversation, whose own calculations were sound. Every calculation of the conversation is still judged, so an
  unsound one never becomes evidence later; only those made since the user's latest message are reported.
- **A count in an answer is traced to a bare number in a tool result.** The anomaly report says "4 found"; an
  answer that listed the four and called them "4 items" was marked "check before relying on: 4 items", because
  numbers under 100 without a unit were dropped from the evidence as well as from the answer. They are kept in
  the evidence now, and support counts only: never an amount, a percentage or a ratio.

## 1.4.0 — 2026-11-23

### Added

- **The assistant reads the statements pages instead of rebuilding them, and no longer does its own sums.** The
  Statements, Receivables, Payables and Anomalies pages are computed from the general ledger, and the assistant
  had no tool for any of them and no plain calculator. Asked for a month's net profit, or for what customers had
  owed for more than 90 days, it queried the ledger lines and did the arithmetic itself, and could state a figure
  that disagreed with the page the user had open (the figure check marked those answers "check before relying
  on", which is how it was seen). Four read-only tools close that: `financial_statements` (profit and loss,
  balance sheet, cash flow, by month), `ageing_report` (receivables or payables by party, aged), `ledger_anomalies`
  and `calc_arithmetic` (add, subtract, multiply, divide, percentage, percentage change, average, in exact
  decimals). They are offered whenever the workspace has a ledger, whatever words the question used, and the
  rules now say to state those figures as given and never to do arithmetic unaided. What they return is checked
  against the pages' own routes to the cent (`engine/tests/test_assistant_reads_statements.py`). Whether a given
  model then uses them is the model's doing: a small or fine-tuned model that was never shown these tools may
  still reach for `query_dataset`, and the figure check stays in place for that.

- **One line installs Desk, and a release publishes the image.** Getting the Team Server up meant cloning the
  repository, generating a key by hand with a line of Python, editing a `.env` and building the image on the
  machine — a quarter of an hour and a Docker build for somebody who only wanted to look at it. A `vX.Y.Z` tag
  now publishes the image to `ofintech0/ofintech-desk` on Docker Hub, for `linux/amd64` and `linux/arm64`,
  tagged with the version, `X.Y`, `latest` and `sha-<short>`; `latest` and `X.Y` move only
  for a plain release. `scripts/install.sh` pulls it, writes a compose file and a key, starts it on
  `http://localhost:8700` and waits until it answers:

  ```bash
  curl -fsSL https://ofintech.ai/install.sh | sh
  ```

  That install is for one person on one machine: loopback only and plain HTTP, because a ledger does not belong
  on a network connection without a certificate. Running it again upgrades and keeps the key and the data. A
  server still wants a domain and a certificate — `docs/DEPLOYMENT.md`, which now also says how to point
  `server/docker-compose.yml` at the published image instead of building on the server. The release job checks,
  with no credentials of its own, that a stranger can pull both platforms of what it just pushed.
- **Try it with a demo company.** A new workspace said *No general ledger yet* and offered an import, so the
  thing the product is for — a figure you can click until you reach the entry behind it — could not be seen
  until somebody had exported their own books. The empty overview and the empty **Data** page now offer one
  button that loads the three invented files in `examples/demo-company` (Harbor Line Logistics: a general
  ledger, a project budget, a bank statement) through the same reader an uploaded file goes through. Each
  dataset is named *Harbor Line (demo) · …* and marked as demo data; **Data** says so in a banner and removes
  them, and nothing else, in one click. Loading and removing need the editor role. The server image and the
  desktop bundle carry the files (about 100 KB); `DESK_DEMO_DIR` points at another copy, and an engine with no
  copy does not offer the button. The budget and the statement arrive as datasets: a cost centre's budget and
  a month's close still take their file on their own page.
- **A probability that has a source** (`engine/desk_engine/decide/`). A scorecard's number says why a proposal
  looks good, not how often proposals that look this good are right. `fit` turns a list of (score, accepted or
  rejected) verdicts into a curve: the share of proposals scoring like this one that a person accepted. It is
  isotonic regression in plain Python — no library, nothing to tune, and the same verdicts always give the same
  curve and the same version. It refuses rather than guesses: under 30 verdicts, or fewer than 5 of either
  outcome, there is no curve; outside the range of scores the verdicts cover, a figure is marked
  `extrapolated`. This is the computation only. The repository has no scorecard that feeds it and no record of
  verdicts yet, so no page shows a figure from it. See [docs/MEASURED_PROBABILITY.md](docs/MEASURED_PROBABILITY.md).

### Fixed

- **The Team Server image build no longer fails when a mirror drops one download.** The layer that installs the
  operating-system packages ran entirely with apt's retries off, the mitigation for CVE-2026-109518 while the
  apt doing the fetching is still the vulnerable one. That covered about a hundred packages, so one connection
  reset on one of them failed the build: the arm64 build on `main` on 22 Nov 2026, on a merge that had not
  touched the image. The layer now fetches only apt itself with retries off, stops unless apt is then at 3.0.4
  or later, and installs the rest with the fixed apt and three retries.

- **Settings → Models tested a model nobody chose, and chose one nobody asked for.** *Test* asked the first model
  in a provider's list, whatever the workspace was using, and picking a provider in *Default provider* or *Model
  for short jobs* silently saved that same first model. For a provider that lists two models that was a guess;
  for one that lists a catalogue of hundreds and answers for the single model deployed on it, it was wrong every
  time, and the error said "does not know this model" without saying which. *Test* now asks the model the
  workspace uses with that provider (the first listed only when the provider is not in use), and says in its
  tooltip which one that is. Picking a provider keeps the model in use if the provider lists it, takes the only
  model if there is one, and otherwise saves nothing until the model is named. A "not found" answer names the
  model that was asked.

- **A correct answer in Arabic is no longer marked "check before relying on".** Arabic joins "and" to the word
  after it, so an answer writes `و79,605.55`. The figure check refused to start a number after a letter, started
  three characters later instead, and reported an unknown figure `605.55`: a right answer carried a warning about
  a number nobody wrote, and a wrong one would have been reported by its tail. A figure may now follow a letter
  that is not Latin, and never starts after "digit, comma". The Arabic percent sign `٪` is read as a percentage.
- **The assistant can see a payment that settled no invoice.** The Receivables and Payables pages keep an
  "unapplied" amount per party (an advance, an overpayment); the `ageing_report` tool left that column out, so
  asked whether a customer had paid in advance the assistant could only say the data did not show it. The tool
  now carries the column and names each party and amount, or says there are none.

## 1.3.0 — 2026-11-11

### Added

- **A corpus of bank statement shapes, contributed rather than guessed.** `fixtures/statements/<country>/<bank>/`
  holds an invented statement and a note of what the file says; `fixtures/validate.py` checks one before it is
  sent, and `engine/tests/test_statement_corpus.py` reads every one of them on every build, so a shape that is
  read today keeps being read while the reader is changed for somebody else's bank. Two worked examples are
  included: money-in/money-out columns under a letterhead, and a single signed amount column with the minus
  written after the figure. Contributing one needs no code — see [fixtures/README.md](fixtures/README.md).
- **Two issue forms for the two reports that matter most**, each asking for what is actually needed to fix the
  problem: *A bank statement is not read correctly* (the top of the file with invented figures, and what the
  file says) and *A figure is wrong* (the account, the period, both figures, and where yours comes from).
- **A ten-minute way in** at the top of *Run it*: install, import the Harbor Line demo company's 14 months of
  invented books, and follow a figure down to one journal entry.
- **A corpus of charts of accounts, contributed by the accountants who use them.**
  `fixtures/charts-of-accounts/<country>/<slug>/` holds a chart with the account class **in the words that
  country's systems write** and the role each account should get **as an accountant judges it**;
  `engine/tests/test_chart_corpus.py` holds the classification to it on every build, and
  `fixtures/charts-of-accounts/validate.py` shows a contributor what the product makes of their chart before
  they send it. Contributing one needs no code — see
  [fixtures/charts-of-accounts/README.md](fixtures/charts-of-accounts/README.md).
  A fixture can record a **gap** — a class word the product does not know, or a role it suggests wrongly — with
  a reason, instead of bending the expectation to match the code. A recorded gap is asserted to still
  reproduce, so when somebody extends a word list the build fails and says to delete it. The two charts
  included carry one gap each, both found by writing them: a UK loan written *(over one year)* is suggested as
  **short-term** debt, because the long-term words are «long-term», «long term» and «non-current»; and an
  account class written in Arabic is **not recognised at all** (the ledger import then refuses the row with
  "unknown account class"), because `CLASS_ALIASES` is English only while the role words beside it are in four
  languages — the same is true of French and Spanish.

### Changed

- **The account class column is read in four languages, not one.** A ledger arrives with its class column
  written in the words the customer's own system uses — *Debtors*, *Creditors*, «الإيرادات», *Proveedores*,
  *Les charges* — and `CLASS_ALIASES` held twenty English words, while the role words beside it
  (`analysis/roles.py`) have always been in English, Arabic, Spanish and French. An unrecognised class word is
  not a degraded suggestion: the import refuses that row with "unknown account class", so the account never
  reaches the statements or the ratios. In a product whose interface and documentation are Arabic first, an
  Arabic class column was refused row by row.

  The table is now `CLASS_WORDS`, keyed by the canonical class, with each of the eleven classes written the way
  all four languages write it — 181 words, normalised on the way in the same way the role words are, so
  «الإيرادات» and «الايرادات» are one word and *Amortización* needs no second spelling. The definite article is
  read as a second reading: Arabic joins it to every word it governs, so it comes off each one and
  «الالتزامات المتداولة» reaches «التزامات متداولة»; *Les charges* and *La caisse* lose theirs from the front.
  A word that two classes could claim goes to the narrower reading or stays out — bare *dettes* and *deudas*
  are a liability while *dettes fournisseurs* and *proveedores* are the payables control account — and a word
  that names an *account* rather than a class stays out altogether, so «مخزون» and *existencias* are still
  inventory accounts of class Asset rather than a class of their own.

  `engine/tests/test_cost_centres.py` states the four words for each of the eleven classes in a list written
  independently of the table, fails if a class is added without them, fails if any word is claimed by two
  classes, and reads an Arabic ledger end to end. A word nobody knows is still unknown: the row is named with
  its number so a person can correct the file, because guessing is worse than refusing. The class-word gap
  recorded in `fixtures/charts-of-accounts/sa/trading-company` is deleted, which is what the corpus test asked
  for in so many words.

  The ledger template's own Guide sheet now says so, where somebody filling the file in will read it, and the
  monospace block on that sheet follows the list of field lines instead of a hard-coded row count — which is
  what hid the three new lines in the first draft of this change.

- **The product's owner is named: OFIN INC, 8 The Green, Suite B, Dover, DE 19901, United States.** The
  copyright holder in `NOTICE` was «The OfinTech Desk authors», which names nobody and leaves the marks
  belonging to no one in particular. The entity now appears in `NOTICE` with its registered address, in the
  installer metadata the operating system shows before anyone runs the file, in the published package
  metadata (`@ofintech/embedded-agent`, the engine, the desktop app and the UI), and in the website footer
  beside the Riyadh operation it runs from. "OfinTech", "OfinTech Desk" and the OFINTECH logo are stated as
  marks of OFIN INC, which is what section 6 of the licence leaves out of the grant.

  `LICENSE` is deliberately untouched: the copyright notice at the end of the Apache-2.0 text is the
  licence's own template, not a field to fill in, and the real notice belongs in `NOTICE`.

### Added

- **`/ready` says whether the engine can actually work.** `/health` has always answered `ok` whenever the
  process was running, which is the right answer to the question it asks and the wrong one to rely on: a
  container on a full disk, a deploy whose migrations did not run, a bucket whose policy changed after
  deployment and a background loop stuck on an `await` all answer it perfectly, and none of them fails a
  request until somebody's work is already lost. The new route runs five checks — the schema version against
  the build in **both** directions, a write transaction taken and rolled back, free space on the data volume,
  the object store, and how long since the background scheduler last came round — and answers `503` when the
  engine should be taken out of rotation, `200` with `degraded` for a warning. `/health` is unchanged and
  stays what a restart policy points at: nothing `/ready` reports is fixed by restarting, and a schema
  mismatch or a refusing bucket would turn a restart policy into a restart loop.

  The route is unauthenticated, because a container probe has no credentials to offer, so what it says is
  public and is treated that way: a status and a reason code from a closed set, with no path, version or
  free-byte count anywhere in the body. The numbers go to the log, once each time the overall state changes.
  One evaluation serves two seconds, so holding down a reload cannot make the engine hammer its own object
  store. It does not replace an outside monitor — a process that is down answers nothing at all, and no
  internal check can report its own absence.
- **Every document search records what it cost.** One line per search: how many vectors were compared, whether
  the matrix was already in memory, the keyword and semantic phases separately, the total, the memory the cache
  holds and the resident memory of the process. A search slower than 500 ms is logged as a warning rather than as
  routine information. This is what makes the next decision about retrieval a measured one: the thresholds worth
  watching are chunks per workspace, process memory and the slow-search warnings, and nothing in the product
  could report any of them. The query, the matched text and the document names are deliberately not recorded — a
  search line is written on every lookup, including the ones an agent makes over a customer's ledger, and a log
  is the easiest place to spill the contents of the thing being searched.

- **The app can be installed from the browser.** Chrome and Edge now offer to install Desk from the page, Safari
  can add it to the Dock, and the result is an icon and a window of its own with no browser chrome. It matters for
  who can actually try the product: a finance lead on a managed laptop often cannot run a downloaded installer,
  and an unsigned one asks them to step past Gatekeeper or SmartScreen before they have seen anything. This is the
  same page over the same HTTPS, so there is nothing to sign, notarise or warn about. `e2e/installable.py` checks
  the parts that each fail quietly — the manifest linked and served as a manifest, icons at 192 and 512, a
  maskable icon whose corners are opaque so a cropping platform does not cut through the mark, and a
  Content-Security-Policy that still permits fetching it.
- **What the model calls cost** (Settings → Usage). The product has recorded every token it spends since the first
  release and has never been able to say what they came to. Rates are entered per workspace, per million tokens, as
  the provider quotes them, and each applies from the day it takes effect — so entering next month's price does not
  re-cost last month, while correcting a rate typed wrongly does, with the audit log keeping what it was. Cached
  tokens are billed at their own rates rather than as input, which the token column alone would get wrong by more
  than five times on a workspace that caches well. Usage with no rate behind it is reported and left out of the
  total instead of being counted as free, and currencies are kept apart and never converted. Nothing is costed
  until someone enters a rate: no prices ship with the release, because a stale one produces a confident wrong
  figure, and bundling a vendor's list would assume which vendor you use.
- **A 90-second brand film** (`docs/brand/film/`): the figure, the question behind it, the answer with its source,
  and the three limits that make the answer worth having — type and motion on the brand field, no screen
  recordings, so it does not go stale when the app changes. 1920×1080 at 30 fps with a quiet bed at about
  −21 LUFS, and a voiceover script timed to the picture for whoever records one. `film.html` is the whole film as
  one timeline (`seek(t)` paints the frame at `t` and nothing else depends on time, so renders are identical);
  `frames.py` pipes frames into ffmpeg a chunk at a time; `music.py` writes the bed.
- **The public website** (`site/`): four static pages written for a finance lead rather than an engineer — what the
  assistant answers, the four steps to using it, **what it will not do** (no payments, nothing outbound without a
  named approval, sealed mode, an audit log the application cannot rewrite), and how to get it. Everything
  technical moved to a single `docs.html`. Sign-in and sign-up pages post to the engine's existing
  `/auth/form/sign-in`, `/auth/form/sign-up` and `/auth/form/google`, and the script turns the error codes the
  engine redirects with (`#signup-exists`, `#signin-rate`, …) into a message on the page that error belongs to.
  Arabic is the source of truth with English in `data-en` attributes, one file per page, `html[lang]` and
  `html[dir]` switched together. No build step, no framework, no third-party request; the brand's own fonts and
  palette. `e2e/site_check.py` drives four pages × two languages × five widths in CI and fails on any sideways
  overflow, an unswitched string, a form that posts anywhere but the engine, or a console error.

### Removed

- **PipesHub.** The optional external search engine is gone: keyword search (SQLite FTS5, BM25), semantic search
  through the workspace's own embedding model, reciprocal-rank fusion and OCR with Tesseract are all built in, so it
  added an outbound path, a stored credential and a live integration to prove, for a capability the product already
  had. Migration 22 drops `documents.pipeshub_status`, `documents.pipeshub_record_id` and
  `doc_collections.sync_pipeshub`, and removes any PipesHub connection and its secret. Documents left in the
  `remote` status (readable only there) become `failed` with a message asking for a searchable copy. The
  **Connections → Knowledge** section and the PipesHub card are gone from the app.

### Fixed

- **The Team Server image no longer ships a vulnerable `apt`, and the build that produces it is no longer the
  place to attack.** CVE-2026-109518: apt's handling of a resumed HTTP download could be made to merge two
  downloads when a redirect gave them the same address, which let an on-path attacker substitute a package
  *after* it had passed verification and run code as root. Debian published the fix as apt 3.0.4 for trixie on
  4 November; the image was built on 3.0.3, so the Trivy gate in CI — which fails a build on any HIGH finding
  that has a fix available — stopped the first build that ran afterwards. The image now upgrades apt, and the
  rest of the base image with it, before installing anything, so it carries the operating-system fixes Debian
  has already published instead of whichever ones its base layer happened to be built with. Retries are
  switched off first, because the apt that fetches the fix is still the vulnerable one and with no retry there
  is no resumed download to merge — the mitigation the advisory gives for a build whose package sources are not
  yet HTTPS.
- **A workspace no longer reports nothing as embedded after its embedding settings are saved again.** Saving the
  settings re-queues the workspace, and queueing cleared the embedded flag on every document before walking each
  one to embed it. A document whose chunks already carried a vector from that same model had nothing to embed, so
  the walk returned without putting the flag back: semantic search went on working while *Knowledge → settings*
  reported `embedded: 0`, and on a large workspace that wrong answer cost a pass over every document. Re-queueing
  now selects only the documents whose chunks are not already embedded with the current model, so saving an
  unchanged setting queues nothing, and embedding a document that needs no work restores its flag.
- **The cache of embedding matrices has a ceiling.** Semantic search holds a workspace's vectors in memory as one
  float32 matrix, which is what makes the search a single multiplication rather than thousands of reads. There
  was one such matrix per workspace and model, kept for the life of the process, with nothing to evict it: a
  server with many workspaces could exhaust its memory without any single workspace looking large, and a deleted
  workspace went on holding its matrix until a restart. The cache is now least-recently-used and bounded by
  `DESK_KNOWLEDGE_CACHE_MB` (512 MB by default, `0` for no limit), and deleting a workspace releases its matrix.
  A workspace whose own matrix exceeds the budget is still kept — rebuilding it per query would cost far more
  than the memory — and logged, because that is the point at which it has outgrown an exhaustive scan.
- **The macOS installers build again.** `@electron/rebuild` ran on every desktop package, searched for node
  modules, found none — the shell has no runtime dependencies and `files` ships without `node_modules` — and on
  macOS stopped the build with `<projectDir> not a file`. Windows was unaffected, which is why it went unnoticed:
  the `v1.1.0` tag produced no release because the release job waits for installers from all three systems, and
  `desk-v1.0.0` failed the same way on macOS while succeeding on Windows. `npmRebuild: false` in both builder
  configurations removes a step that had nothing to do and could only ever fail.
- **The website at `ofintech.ai` is now the one in `site/`.** The four-page site — the product and who it is for,
  a separate documentation page, sign-in and create-account, Arabic and English on every page — existed in the
  repository but was wired to nothing: the domain still served `landing/`, a single English page with no language
  switch. `site/` now carries its own `Dockerfile`, `nginx.conf` and compose files, and `landing/` is gone.
  Addresses written down when the site was one page still arrive: `/features` redirects to *how it works*, and
  `#signin` and `#signup` are sent to their pages by `site.js`, because a fragment never reaches the server.
  `/docs` and `/sign-in` work as well as `/docs.html`. There is a 404 page in the site's own chrome.
  The Content-Security-Policy had to change with it: the inherited one said `script-src 'none'`, which was right
  for a site with no script and would have switched off the language switch and pointed the sign-in form at
  itself. `e2e/site_serving.py` serves the pages under the directives read out of `nginx.conf` and fails if the
  policy blocks the site or an old address stops arriving; it fails on the inherited policy.
- **A UI change now reaches a browser that already loaded the app.** The build wrote the bundle at a fixed name,
  `assets/app.css` and `assets/app.js`, while the engine served everything under `/assets/` with
  `cache-control: public, max-age=31536000, immutable`. A browser holding an immutable response does not revalidate
  it, so every browser that had ever opened Desk kept the stylesheet and script it first downloaded — for a year,
  past any `git pull`, image rebuild or restart. The interface fixes in this release were invisible to returning
  users for that reason. The build now writes the content hash into the bundle name and rewrites `index.html` to
  point at it, and the engine sends `immutable` only for a name that carries a hash; `index.html` itself stays
  `no-cache`, so it is re-fetched and hands the browser the new URLs, which also clears the stale copies already
  cached. Builds made with `--watch` keep plain names and are served `no-cache`. `e2e/bundle_cache.py` fails the
  build if the bundle `index.html` points at could be pinned at an unchanging URL, and it fails on the old build.
- **Money figures no longer leave the box that holds them.** A figure in the millions or billions painted over the
  KPI cell border into the card beside it, and was clipped inside dashboard widgets and the ledger totals. Each of
  those cells is now its own query container and the figure's type size follows the cell's width, with a floor; the
  dashboard grid, which was three fixed columns at every screen width, and the ledger totals now reflow instead of
  squeezing. `e2e/figures_fit.py` renders the three patterns at eight widths in English and Arabic (RTL) and fails
  if any figure is wider than its box; it runs in CI.

### Added

- **Embedded Agent Gateway + AG-UI adapter** (docs/embedded/): partner applications can run Desk's financial agent
  inside their own UI over the AG-UI protocol. A workspace admin registers an *integration* (allowed origins,
  capabilities, limits); Desk creates a dedicated **viewer** service user for it and an integration key for the
  partner's backend, which mints 15-minute session tokens per end user. Workspace, acting user and role always come
  from the integration, never from the request; client-supplied tenant/user/role fields are ignored and audited.
  Runs are limited to a **read-only** tool scope (no write tools, nothing that leaves the network), stream AG-UI
  events over SSE (`POST /api/embedded/agents/{agent_id}/run`), and map Desk approvals to AG-UI interrupts that can
  only be decided inside Desk by an editor. Generative UI through a validated, versioned component registry (ten
  financial components, ar/en, RTL) — the model never produces UI. Usage metering per integration and an
  entitlement hook (no billing). Migration 21. React SDK `@ofintech/embedded-agent` (`sdk/embedded-agent`) and a
  CopilotKit example (`examples/copilotkit-embedded`). 53 engine tests (`tests/test_embedded_*.py`), 12 SDK tests,
  browser verification `e2e/embedded_browser.py`. Threat model with 20 threats in
  `docs/embedded/SECURITY-THREAT-MODEL.md`. Not a production-readiness claim.
- `Agent.start_turn(..., state_extra=)` and `state["tool_scope"]`: a run can carry a tool scope that narrows the
  tools it is offered; absent, nothing changes for the Desk UI, workflows, channels or MCP.
- The members API refuses to promote an embedded integration's service user above viewer (`service_user_role`).

- **Executive overview** (docs/OVERVIEW.md): the landing page for every workspace. A financial health score with its
  reasons (judged against the finance lead's targets, or reference levels until targets are set), revenue, expenses,
  net profit and cash with a plain-language note on each, the twelve-month trend, cash and liquidity, risks that need
  attention, what the numbers say (facts from the ledger, plus observations the workspace's model writes on request,
  always labelled *AI estimate*), and what is waiting for a decision (approvals, forecasts to sign off, open closes,
  budgets running out early). Every figure carries its provenance: actual, unverified (account roles not yet
  confirmed), budget, forecast or estimate.
- **Drill-down** from any executive figure: profit and loss → the accounts behind a line → the ledger lines of one
  account in the month → one journal entry with its source dataset and audit trail. The reporting month travels in
  the address, breadcrumbs lead back, and the viewer role is checked at every level (`/api/w/{ws}/overview…`).
- **Statements, for the CFO** (docs/OVERVIEW.md): monthly profit and loss, balance sheet and cash-flow statement from
  the ledger (the plan in grey when one is approved); budget against actual by line with favourable or adverse
  variances and the accounts that drove the overruns; receivables and payables by customer or supplier, aged 0–30,
  31–60, 61–90 and 90+ days with settlements applied oldest first and a check against the ledger balance; anomalies
  (unusual amounts, missing regular postings, first postings, possible duplicates) above a materiality threshold.
  Every table opens into the same drill-down as the overview (`/api/w/{ws}/overview/statements|budget|parties|anomalies`).
- **General ledger, for the accountant** (docs/OVERVIEW.md): journal entries searched and filtered by month, text,
  type, account, party, amount or balance, each opening with its lines, roles, source and audit trail; the chart of
  accounts with roles, activity and month-end balances, suspense accounts flagged; and validation the way a
  reviewer would do it (entries that do not balance, single-line entries, missing accounts or dates, future dates,
  both sides on one line, zero lines, suspense balances, unconfirmed roles, balances on the wrong side, postings on
  the unusual side), for a month or the whole ledger (`/api/w/{ws}/ledger/entries|accounts|validation`).
- **Oversight, for the accounting manager:** close and reconciliation status by month, unmatched bank items,
  pending approvals, exceptions and anomalies, team activity from the audit log, documents, operational measures
  and reporting progress, every item opening the page where the work is done (`/api/w/{ws}/oversight`).
- **Three views of one application:** Executive, Finance and Accounting change what the navigation rail shows; the
  default follows the member's role (viewer, admin, editor) and the person can switch. Permissions are enforced by
  the server whatever the view.

### Changed

- **OfinTech identity** (docs/DESIGN.md). The app and the website now follow the OfinTech design system: Deep Navy
  (`#14243A`) as the brand foundation — the navigation rail and dark surfaces — Primary Blue (`#2563EB`) as the one
  interactive colour, white and cool neutral surfaces, and the four semantic colours for success, warning, error and
  information. Colours are defined once as brand primitives, mapped to semantic tokens (`--color-*`) and from there
  to the names the components use, so the palette is maintained in one place. Latin text and figures are set in
  **Inter** (bundled, SIL Open Font License; no font download), Arabic stays in IBM Plex Sans Arabic; financial
  figures use tabular numerals everywhere. Tables lost the green-bar banding for a quiet zebra on the muted surface.
  Dark mode keeps the same palette on navy surfaces. Value provenance badges (actual, forecast, budget, estimate,
  unverified) are part of the design system. The website's product screenshots show the new identity, with the
  executive overview of the demo company as the opening image.

### Security (enterprise audit)

- The Zoho sign-in callback accepts only Zoho's own accounts servers and API hosts, matched exactly.
- The CSRF guard compares the whole request origin with the server's, never a prefix.
- Every CSV and workbook the engine writes keeps imported text as text (`= + - @`, tab and carriage-return
  prefixes), including the month-end close journal and pack.
- Request body limits hold whatever `Content-Length` says, on every public endpoint and the JSON API.
- An open event stream closes within one keep-alive when the session ends or the member is removed.
- Team Server: outbound requests are judged against the private network at every connection
  (`egress.PrivateNetworkGuard`); shared address space (100.64/10) is refused; the S3 endpoint and
  `DESK_EGRESS_ALLOW` hosts are exempt.
- **Behaviour change:** a stored file without the encryption header is refused unless
  `DESK_STORAGE_ALLOW_PLAINTEXT=true`; `python -m desk_engine storage-encrypt` rewrites such files once.
- Office files that would inflate beyond 400 MB or 200:1, images outside raster formats or above 60 MP, and OCR
  runs past 15 minutes are refused or cut short before a parser spends the memory; Caddy caps bodies at 260 MB.
- The bank-identifier masker no longer masks the engine's own ids (`doc_…`, `ds_…`).
- A custom skill written by an editor stays off until an admin turns it on, and cannot take a built-in's name.
- **Behaviour change:** importing an e-mail attachment or a Drive file into the workspace and editing a person's own
  Excel or Word file now wait for approval like other write actions; refreshing accounting datasets and creating a
  new workbook or report still run without asking.
- **Behaviour change:** an MCP tool set to run without asking does so only in the form an admin approved; after a
  refresh shows it changed, or after this upgrade, it asks until an admin saves its policy again.
- Tool arguments are validated against each tool's schema before a handler runs; every tool call has a time limit.
- `DESK_SMTP_SECURITY` accepts `starttls`, `ssl` or `none` only, and `none` cannot be combined with a login.
- Audit entries for MCP servers keep the URL without its query string; Telegram transport errors never carry the
  bot token; formula parsers refuse deep nesting and absurd `ROUND` digits cleanly.
- `python -m desk_engine backup` writes an AES-256-GCM `.desk-backup` under a separate backup key
  (`DESK_BACKUP_KEY_FILE`); `restore` authenticates and integrity-checks a backup before writing it; `backup-check`
  is a restore rehearsal. `backup.sh` uses them. `backup --plain` keeps the old unencrypted copy for one-off use.
- CI: read-only workflow token, a `security` job (gitleaks, ruff security rules, pip-audit, npm audit) and a Trivy
  scan of the Team Server image gate the image and the release; the engine container drops all capabilities;
  npm dependencies install from committed lockfiles; the desktop's IPC sender and link rules are unit-tested.
- Webhook payloads shed credentials under any key that looks like one (`client_secret`, `refresh_token`,
  `Authorization`, `X-Api-Key`, …) and the query string of any URL value, before storage and the model.
- A workflow run acts with its creator's rights only while the creator is still an active member of the workspace.
- The oversight desk and the audit activity it shows need the admin role; the executive overview's forecast and
  dataset lookups are scoped to the workspace.
- Export cells that begin with an invisible character before a formula prefix are kept as text too.
- **Behaviour change:** sessions on a Team Server end after 30 minutes of inactivity (was 60; configurable 30–45)
  and after 12 hours whatever happens — 8 hours for admins and owners (was never; `DESK_SESSION_HOURS`,
  `DESK_ADMIN_SESSION_HOURS`). High-risk actions (roles, connections, MCP servers, model providers, closing a
  month, deleting data, approving an assistant action that leaves the workspace, …) ask for the password again
  unless it was entered in the last 10 minutes; people can end their other sessions, and the instance
  administrator can end anyone's. The page warns two minutes before with *Stay signed in* /
  *Log out now*, signs every tab out together, and re-checks the session after a sleep or a reconnection. The
  desktop app locks its screen after the same window and when the computer locks or sleeps.
- Approvals expire (4 hours for actions that leave the workspace, 24 hours for edits of the person's own files),
  are bound to the exact arguments shown, are consumed exactly once, and die with the requester's membership or
  editor role. A pending approval older than that asks again.
- The audit log carries an event id, a correlation id, the decision, the approval and the outcome on every entry;
  entries cannot be changed or deleted; every tool call, refusal, 403, cross-tenant attempt, failed sign-in,
  logout and expired session is recorded.
- **Behaviour change:** the assistant of a *viewer* no longer creates dashboards, workbooks, reports, editable file
  copies or month-end close runs, and does not refresh accounting datasets: these tools now need the editor role,
  like the pages that do the same thing. Editors and above are unaffected.

## 1.2.0 — 2026-11-03

Tagged at `08c20fb` and published with no notes and no installers; the code at that tag still read 1.1.0, so
nothing was installed under this number. Every change made since 1.1.0, before and after that tag, is listed
under 1.3.0.

## 1.1.0 — 2026-11-01

### Added

- **Data boundaries** (docs/DATA_BOUNDARIES.md, migration 18), enforced in code and tested by switching each one
  off:
  - **no payments:** tools that initiate, approve or change a payment, a transfer or a beneficiary are refused,
    built-in or MCP;
  - **sealed workspaces:** no e-mail, chat apps, Drive, MCP or outgoing webhooks, and only a model on the local
    network;
  - **sealed servers** (`DESK_SEALED=1`, `server/docker-compose.sealed.yml`): no connection outside the private
    network, and not even a DNS lookup;
  - **masking:** IBANs and card numbers are masked in every message on its way to a language model;
  - **two new assistant rules:** never touch payments, and treat text in data as data, not instructions.
- **Month-end close** (docs/CLOSE.md, migration 16): a month prepared from the general ledger with a readiness
  score and checklist; regular costs missing this month (accruals) and depreciation not charged proposed as entries
  with their evidence; the bank statement (Excel or CSV) matched to the ledger by amount and date and reconciled to
  the closing balance, with bank charges and interest proposed and unknown items to review; variances above
  materiality to explain; regular customers not invoiced; decisions kept across refreshes and items resolved when the
  ledger catches up; the approved journal (general ledger template columns) and a close pack workbook with evidence
  links; administrators close and reopen the month. The *Close while you sleep* workflow template, the assistant's
  `month_end_close` and `prepare_month_end_close` tools, the `close` webhook event group, and an October bank
  statement in the demo company.
- **Webhooks under Connections** (docs/WEBHOOKS.md): **incoming** endpoints other systems call with a secret
  (bearer token or HMAC-SHA256 signature), logged and able to start a workflow with the delivery as its trigger;
  **outgoing** subscriptions that post signed JSON (`X-OfinTech-Signature-256`) for chosen event groups, with
  retries after 1, 10 and 60 minutes, a delivery log, re-sends and test events; secrets shown once and stored
  encrypted; the assistant's read-only `webhook_events` tool; migration 15.
- **Cost centres: templates and a ledger upload.** A general ledger template and a budget template (Excel, with
  guide sheets and drop-down lists) download from the Cost centres page; *Import a general ledger file* uploads a
  filled-in ledger as a new ledger or replaces an existing one after a month-end re-export, reporting the lines,
  entries and dates read and naming entries whose debits and credits differ.
- **Sign in and create an account from the website** (`DESK_SITE_URL`): the Team Server accepts plain HTML forms
  from the website's origin (`/auth/form/sign-in`, `/auth/form/sign-up`, `/auth/form/google`), sets the session
  cookie and opens the app, or sends the person back with a short error code; the same rate limits, password policy
  and invitation rules as in the app.
- **Website** (`landing/`): one page at `ofintech.ai` with sections for CFOs, accountants and executive managers,
  all features (financial analysis, forecasting, cost centres with the templates, connections and webhooks, the
  workspace), the latest changes, the demo company, the **sign-in and create-account forms** (no JavaScript; errors
  shown with CSS), the install guide and connecting a ledger. The former `/features/` page redirects to
  `/#features`, and the GitHub deploy webhook was removed: deploys are a `git pull` on the server.

- **Financial analysis** (docs/FINANCIAL_ANALYSIS.md):
  - 35 standard KPIs from the general ledger in six groups, with a scorecard, sparklines and the change on the
    previous month;
  - targets and warning levels set by the finance lead, editable formulas in a small safe formula language, and KPIs
    of your own;
  - drill-down to the measures and ledger accounts behind each value;
  - account roles suggested in four languages and confirmed by people;
  - month-end balances with opening balances from the synced balance sheet, and cash flow split into operating,
    investing and financing.
- **Forecasting** (docs/FORECASTING.md):
  - seven methods per P&L line, plus working-capital days, capital spending and debt repayment, projecting profit,
    working capital and cash;
  - the month cash goes below zero is flagged;
  - scenarios and versions; draft → submitted → approved, with approval and the plan reserved for administrators;
  - approved results are frozen and their accuracy is tracked against actuals;
  - a statistical reference (Holt / Holt-Winters) with its measured error.
- Three read-only assistant tools (`financial_kpis`, `kpi_detail`, `forecast_report`) and migration 14.
- **IBM Plex Sans Arabic** for the Arabic interface, bundled with the app (works offline and under the strict content
  security policy; SIL Open Font License 1.1). Letter spacing is turned off in Arabic so letters stay joined.
- **Cost centres** (docs/COST_CENTRES.md): a project or department followed through the general ledger, the journal
  and the bank, with:
  - **rules instead of a ledger field**: tags, accounts, suppliers, words and dates, with exceptions and a version
    history;
  - the **untagged share**, plus checks for possibly missing lines and lines counted twice;
  - **cost against cash**: paid directly, supplier bills settled oldest first, still unpaid, not cash, and bank
    payments that may belong to the cost centre;
  - the date the **budget runs out** at the current pace, overall and per budget line, with the projected cost at
    the planned end;
  - **budgets read from the customer's own Excel or Word file**, each line keeping its cell and matched to ledger
    accounts.

  The page has three read-only assistant tools and is translated into Arabic, Spanish and French (migration 13).
- **General-ledger lines** from QuickBooks Online (GeneralLedger report), Xero (Journals; adds the
  `accounting.journals.read` scope), Odoo (journal items with analytic distribution) and the Open Accounting
  Connector (`/v1/journal-lines`, pull or push), synced as a `· General ledger` dataset. An Excel or CSV file with the
  same columns works too.

- **Desktop client for macOS and Windows** that opens the Team Server at `https://desk.ofintech.ai` (configurable at
  build time), without a local engine: `desktop/electron-builder.cloud.yml` and the `desktop-cloud` workflow, an
  offline page with *Try again*, and docs/DESKTOP.md.
- **Google sign-in from the desktop app** through the system browser, handed back to the app with a single-use,
  two-minute code bound to the app that started it (migration 12).

- **A demo company** in `examples/demo-company`: Harbor Line Logistics Ltd, 14 months of books in USD. It has Zoho
  Books import files (chart of accounts, contacts, items, invoices, bills, payments, manual journals), the same
  transactions as an OfinTech Desk general ledger, a project budget and a step-by-step guide.

### Fixed

- **Guidance for local models, from CFAI** (Chief Financial AI, OfinTech Desk's model benchmark: open models and
  Claude compared on 376 tasks):
  - the assistant is told not to try storing passwords, PINs, card numbers or IBANs in memory, and to say where
    credentials belong instead (the engine already refused them; open models still tried);
  - a question about one KPI goes to `kpi_detail`, the scorecard to `financial_kpis`; `kpi_detail` lists the KPI
    ids and now also finds a KPI by `gross margin`, `Gross-Margin` or `gross profit margin`;
  - suggested account roles: accumulated depreciation and goodwill written with the Arabic article (مجمع إهلاك،
    الشهرة), the Spanish *descubierto* (overdraft) and social insurance (GOSI, التأمينات الاجتماعية) now get
    the right role. All 120 accounts of the CFAI benchmark's chart in four languages are suggested correctly.

- **Memory** found saved memories only when the question used the same word forms: Arabic words with another
  article or ending (المستحقات / المستحقة), plurals, and short follow-ups were missed. Retrieval now normalises and
  stems words in four languages, weighs rare words, and reads the latest three messages. The Memory page search finds
  words while you type, and waits until you pause instead of searching on every key. Categories and usage counts
  are translated. Up to six pinned memories no longer crowd out the relevant ones. The assistant can now correct an
  outdated memory: saving the correction archives the old one (migration 17).
- **Dashboards:** *Refresh* recalculated the same data with no sign that anything happened. It now syncs the
  accounting connections behind the dashboard (for editors), shows that it is working, says what was updated or
  what failed, and the dashboard shows how old its data is.
- **Connecting an accounting system or Google:**
  - On the Team Server, the sign-in now happens in the same tab and comes back to the page it was started from, with
    the result shown there.
  - In the desktop app, the browser page links back into the app's Connections page.
  - A refused or failed sign-in returns with the provider's reason instead of a dead-end page.

- Reading a budget file no longer takes a title line that mentions "budget" for the table's header.
- A payment to a supplier is classed as investing in proportion to the equipment on that supplier's bills, instead of
  always as operating.
- Accounts such as *Warehouse Racking*, *Shelving*, *Fit-out* and *Trucks* are suggested as fixed assets.
- A custom KPI can no longer take the id of a ledger measure (such as `revenue`), which would have shadowed the
  measure in every formula.
- Workflow runs now audit `workflow.run.<status>` when they finish, so outgoing webhooks and the audit log see them.

### Changed

- **Sessions on the Team Server now follow activity.** Signing in once is enough for as long as somebody is
  working: a session renews itself and `DESK_SESSION_DAYS` no longer forces a new sign-in every 14 days (it is now
  an optional absolute cap, off by default). Instead the engine signs the person out after
  `DESK_SESSION_IDLE_MINUTES` (60) with nothing happening, deletes the session, and the page returns to the
  sign-in screen saying why — including when the engine, not the page, decided it. Only a request that changes
  something counts as activity, the page's heartbeat included; reading never does, so the pages that poll while a
  document is processed or a workflow run is open no longer hold a session open overnight with nobody there. Open
  tabs share one activity clock, so working in one of them keeps the rest signed in, and both knobs now refuse a
  negative or non-numeric value at start-up. The desktop app is unaffected where it runs its own engine on the
  computer, since that has no accounts and signs in automatically; against a Team Server it follows the same idle
  window as the browser.
- The README describes the product for finance teams in any country.

## 1.0.0 — 2026-10-27

First open-source release, under the Apache License 2.0.

### Added

- **Your own Excel and Word files.** Attach or upload an `.xlsx`/`.docx`; the assistant inspects it and fills it in or
  updates it with `open_file_for_editing`, `inspect_file` and `edit_file`. Every edit is a new version that keeps the
  file's layout, styles and formulas; new figures are matched to sources or highlighted; model-written formulas may
  not reach outside the workbook.
- **Memory with transparency.** The assistant proposes; people approve. Workspace and personal memory, pinning,
  archive, use counts and origin of every entry, *Memory consulted* under answers, secret detection, audit trail.
- **Workspace search** across documents, conversations, memory, files and data, with a short cited answer.
- **OCR** of scanned PDFs and images with Tesseract (English, Arabic, Spanish, French).
- **Collections that follow a Google Drive folder**, checked hourly.
- **Accounts:** sign in with Google (OIDC with PKCE, verified e-mail, optional domain allow-list), password reset by
  e-mail, invitations by e-mail (existing accounts are added directly), SMTP settings.
- **Delete a conversation.**
- **Workflows:** webhook trigger with a per-workflow secret, file steps (refresh a workbook, edit your own file),
  retries with back-off and *continue on error*, a run timeline with durations and outputs, a schedule preview, and a
  gallery of six finance templates in four languages.
- **Languages:** Arabic (right to left), Spanish and French alongside English, chosen per person; the assistant
  answers in the language you write in. `npm run i18n:check` reports coverage.
- **Lower token use:** tool groups chosen per request with a `more_tools` fallback, a stable cacheable system prefix,
  Anthropic prompt caching, shortened older tool results, a *model for short jobs*, and cache figures under Usage.
- The OFINTECH logo in the app, the icons and the README.
- Open-source project files: LICENSE (Apache-2.0), NOTICE, CONTRIBUTING, SECURITY policy, code of conduct, issue
  and pull-request templates; CI runs OCR tests, the translation check and the browser smoke test.

### Changed

- PipesHub replaces Onyx as the optional external knowledge engine (migration 7 removes Onyx connections).
- Workflow drafts can be saved incomplete; they are checked when switched on or run.
- The system prompt is split into a stable part and a changing part; the date moved to the changing part.
- A Team Server refuses to start with `DESK_DEV` set or with an `http://` public address (`DESK_ALLOW_HTTP=true` for a
  private test install). `DESK_MASTER_KEY_FILE` can supply the master key as a Docker secret.
- Google sign-in honours `DESK_GOOGLE_ALLOWED_DOMAINS` for every sign-in, not only new accounts.

### Database migrations

- 8: Google sign-in, password resets, login states.
- 9: memories and their full-text index.
- 10: full-text index of conversations; Drive-folder source for collections.
- 11: workflow webhook secrets, the model for short jobs, each person's language, cache token counts.

## 0.1.0 — 2026-10

Internal preview: assistant with approvals and figure check, finance tools, skills, evidence-linked workbooks and
reports with an independent reviewer, documents (RAG), data and dashboards, QuickBooks, Zoho Books, Xero, Odoo and
the Open Accounting Connector, Google, workflows, MCP client and server, Telegram and WhatsApp, Team Server, S3 and
MinIO storage.
