# Workflows

A workflow is a trigger plus ordered steps. Runs are stored with their step index, context, log and timings, so they
pause at approvals and resume after a decision or an engine restart. New workflows and templates are saved as
drafts (switched off); a draft can be saved incomplete, but it must be complete before it is switched on or run.

## Triggers

| Type | Fields | Notes |
|---|---|---|
| `manual` | — | **Run now**, or the assistant's `run_workflow` tool (with approval) |
| `schedule` | `cron`, `timezone` | Five-field cron, evaluated in the time zone (default: the workspace's). The editor previews the next five runs. |
| `email` | `query`, `connection_id` | Gmail search, polled about every 5 minutes; one run per new message (`{{trigger.message_id}}`, `{{trigger.subject}}`) |
| `channel_command` | `keyword` | A linked Telegram/WhatsApp member sends `/keyword`; the result is sent back to the chat |
| `webhook` | — | Another system (an ERP, a payment provider, a form) posts an event; see below |

### Webhooks

Save a workflow with the *From another system (webhook)* trigger, then **Create secret**. The app shows the address
and the secret once:

```http
POST https://desk.example.com/api/hooks/workflows/<workflow id>
Authorization: Bearer dwh_…
Content-Type: application/json

{"invoice": "INV-77", "supplier": "Gulf Freight LLC", "amount": 18400}
```

- The response is `202 {"run_id": "wr_…"}`. In steps, use `{{trigger.data.invoice}}` for one field or
  `{{trigger.text}}` for the whole body (a body that is not JSON arrives as text).
- Only a hash of the secret is stored. **Create a new secret** replaces it at once; **Remove** stops all events.
- Limits: 256 KB per event and 30 events a minute per workflow. Events are refused (`409`) while the workflow is
  switched off, and with `401` for an unknown workflow or a wrong secret (the two cannot be told apart).
- On the desktop app the address is only reachable from the same computer; use the Team Server for events from
  other systems.

## Steps

| Type | Does | Output |
|---|---|---|
| `agent` | Runs the assistant with a prompt, optional pinned skills and model; creates a conversation you can open | `{{steps.<id>.output}}` (final answer) |
| `tool` | Calls one tool with templated arguments; tools that write wait for approval | `{{steps.<id>.output}}`, `{{steps.<id>.data...}}` |
| `file` | **Refresh** an evidence-linked workbook or report with the latest data, or **apply edits** to one of your own Excel/Word files (the same edits the assistant makes: `set_cell`, `append_row`, `fill`, `set_table_cell`, …). Saves a new version. | `{{steps.<id>.output}}`, `{{steps.<id>.data.link}}`, `.version`, `.unverified` |
| `approval` | Waits for an editor/admin/owner; rejecting ends the run | — |
| `condition` | Compares a value (`gt, gte, lt, lte, eq, ne, contains, empty, not_empty`); stops or skips the next step when false | `true/false` |
| `notify` | Notifies workspace members (me, admins, editors, everyone) in the app, by e-mail (via connected Gmail), Telegram or WhatsApp | — |
| `loop` | Repeats the steps after it, once for each item of a list | `{{steps.<id>.data.count}}`, `.results` |
| `parallel` | Runs the steps after it at the same time | `{{steps.<id>.data.steps}}`, `.failed` |

Notifications reach **workspace members only**. Messages to outside parties go through tool steps, which need
approval.

### Blocks: `loop` and `parallel`

Both own the steps right after them: `body` says how many. A block cannot hold another block, so there is one
level and one place to look when a run is read.

**`loop`** takes `over` — a template that resolves to a list, such as `{{steps.find.data.invoices}}` — and runs
its steps once per item. Inside them the item is `{{loop.item}}` (`{{loop.item.ref}}` for a field of it,
`{{loop.item.0}}` for the first value of a row), `{{loop.number}}` counts from 1 and `{{loop.count}}` is how many
there are.

- **What counts as a list.** A list is taken as it is. Text that is a JSON list — what the assistant writes when
  a step asks it for one — is read. Nothing at all is an empty list, and the steps inside are skipped. Anything
  else (other text, an object, a single number) is not guessed at: the step fails and says what it was given, or
  is passed over when its `on_error` is `continue`.
- **How much.** A list longer than `max_items` (50 by default, 500 at most) is cut to that length and the run
  says so. One loop runs at most 1,000 steps (`max_items` × the steps inside it); a workflow that asks for more
  is refused when it is saved. The limit is there because a run's log and context are rewritten at every step:
  1,000 steps of plain arithmetic cost 4.0 seconds of the engine's own bookkeeping as 200 items × 5 steps and 7.8
  as 500 items × 2, and left 123 to 148 KB of log and 60 to 78 KB of context (measured 28 Nov 2026 on two cores,
  `calc_sales_tax` as the step; `test_workflow_blocks.py` holds the sizes).
- **What it leaves.** `{{steps.<loop>.data.count}}` and `{{steps.<loop>.data.results}}`: per item, the first 300
  characters of what each step inside produced. A step that was skipped for an item shows nothing for it. After
  the loop, `{{steps.<inner>.output}}` holds what that step produced for the last item.
- **Pauses.** An approval or an assistant step inside a loop runs once per item, and so does a tool that needs an
  approval: a loop is not a way round one, each item waits for a person, and a rejection ends the run at that
  item. An assistant step opens one conversation per item, with the model's cost each time. The loop's place is
  stored in the run's row beside its step index, so the run picks up the next item when it continues — after an
  approval, and after the engine was stopped and started again. If the workflow's steps are edited while a run
  waits inside a loop, that run stops and says why.
- A `condition` inside a loop that is set to *stop* stops the whole run, as it does anywhere else.

In the run's timeline a step inside a loop says how many items it ran for; that is not the number of tries.

**`parallel`** runs its steps together instead of one after another, which is for several slow calls that do not
depend on each other. Only `tool`, `file` and `notify` steps may run this way: a workflow that puts anything else
in the block is refused when it is saved. A tool that needs an approval fails there when the run reaches it,
because an approval stops the whole run, which is the opposite of running beside something else; no approval is
asked for. Each step keeps its own retries and its own `on_error`. The block fails when one of its steps fails
and that step is set to stop — unless the block's own `on_error` is `continue`, in which case
`{{steps.<block>.error}}` holds the reason — and what the other steps produced is kept either way. If the engine
is stopped in the middle of a block, the block runs again from its start.

### When a step fails

Tool, file and notify steps can **try again** up to five times. The first wait is set per step (10 seconds to 15
minutes) and doubles after each try. After the last try the step either **stops the run** (the default; the
workflow's owner is notified) or **continues with the next step**, in which case `{{steps.<id>.error}}` holds the
reason. Assistant steps can also continue after an error.

### Run timeline

Each run shows one line per step: done, failed, running, waiting, skipped or not run; how long it took; how many
tries it needed; its output; and links to the assistant's conversation or the file version it produced. The full log
stays available underneath.

## Templating

`{{trigger.text}}`, `{{trigger.data.<field>}}`, `{{steps.<id>.output}}`, `{{steps.<id>.data.<field>}}`,
`{{today}}`, `{{workspace.name}}`, `{{workspace.currency}}`, and inside a loop `{{loop.item}}`,
`{{loop.number}}`, `{{loop.count}}`. These are plain lookups: there are no expressions or
code. A value that is exactly one variable keeps its type, for example a number in tool arguments.

## Templates

The Workflows page offers ready-made routines, shown in each person's language and saved switched off:

| Template | Trigger | Steps |
|---|---|---|
| Month-end pack | 2nd of the month, 07:00 | build the actual-vs-budget workbook → controller approval → tell the team |
| Weekly receivables follow-up | Mondays 07:30 | overdue invoices by age and reminder drafts (not sent) → anything overdue? → post the summary |
| Supplier bills due this week | Thursdays 08:00 | bills due in seven days and cash needed → approve the payment list → confirm |
| Bank statements from e-mail | an e-mail from the bank with a statement | save and read the statement → share |
| Event from another system | webhook | check the event → needs a decision? → approval |
| Refresh a workbook every morning | working days 06:00 | refresh the chosen workbook (two retries) → tell me |
| A question on a timetable | Mondays 08:00, or the rhythm you choose | the assistant answers your question → the answer is sent to you |

The API: `GET /api/w/{ws}/workflow-templates?lang=ar` and `POST /api/w/{ws}/workflows/from-template`
(`{"key": "month_end_pack"}`).

### A question on a timetable

The last template is filled in where it is offered: write one question about the books, choose how often it is
asked (every working day, every Monday, the 1st of each month) and at what hour, and it is saved, switched off,
as a workflow named after the question. It has two steps: an assistant step that asks the question as of the day
it runs, and a notification to you with the answer, in the app and by e-mail when Gmail is connected. Open it to
see the next run times in the workspace's time zone, change the day in the timetable, add recipients or a
condition, and switch it on. The assistant answers with the same read-only tools and the same access as in a
conversation, and each run keeps the conversation it produced.

From the API the same four choices go with the key, and each may be left out:
`{"key": "scheduled_question", "question": "Which five customers owe the most?", "every": "week", "hour": 8, "email": true}`.
`every` is `day`, `weekday`, `week` or `month`; `hour` is 0 to 23. They are read for this template only.

## Running

Schedules and e-mail triggers run while the engine runs. On the desktop that means while the app is open; the Team
Server runs around the clock.
