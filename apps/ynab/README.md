# YNAB (AppLoad app)

Your YNAB plan on the tablet, set like a daily ledger. Thick and thin black rules, small sans capitals for
labels, and three colours with one job each: red means something needs a decision, an ochre dot marks a target
that still wants money, green is money coming in.

- **Plan.** Ready to Assign at the top (tap it to assign or take money back), a *Needs you* box with one action
  per line (cover an overspend, approve purchases, fund a target, assign what's left), then every group as a
  ledger: Assigned, Spent, Left, and a last column that shows when a bill is due (with a tick once it's paid) or
  how much a day an everyday category can spend for the rest of the month. Each page ends with its totals under a
  double rule, and a fact strip: days left, next bill, age of money, last synced.
- **Entry slip.** Cover, fund, change assigned, move money out, take back and assign all use one slip: pick where
  the money comes from or goes (with what each category has left now and after), type the amount on the till
  keypad (`00` and `⌫` included), and confirm. Nothing changes in YNAB until you do.
- **Category.** What was assigned and what was left after each purchase this month, the target in words, the note,
  and a twelve-bar strip of what the category spent over the last year.
- **Registers.** Each account with a running balance, scheduled transactions as *Coming* rows with the balance they
  leave, and a *Brought forward* line where a month ends. Tap a transaction to change its category, mark it cleared
  or approve it.
- **To approve.** New bank imports; approving one with no category asks for one first.
- **Add** (in the strip at the foot). A new transaction: payee (the ones you use most are offered as you type,
  with their usual category; other accounts appear as transfers), category, account, date, repeats, memo,
  cleared and a flag, with the amount on the till keypad. A date after today, or *Repeats*, makes a scheduled
  transaction (today's one is entered and the schedule starts at the next date).
- **Split** (beside the category on *Add*, once there's an amount). One line at a time on the keypad, each with
  its category; *The rest* fills what's left, and *Done* appears when the lines add up. The transaction goes to
  YNAB with no category of its own and the lines as subtransactions; each category moves on the page at once.
  Not for transfers or scheduled transactions (YNAB's API can't create a scheduled split). Change the amount
  afterwards and *Add* waits until the split is redone.
- **Reconcile** (tap *Reconcile* at the foot of a register). Type the bank's cleared balance (what you owe, for
  a card or loan); anything the bank already shows can be cleared from the same page. If it matches, every
  cleared transaction is marked reconciled; if not, an adjustment goes in first, as YNAB does.
- **Coming up** (tap *Next bill* on the plan, or a *Coming* row in a register). Every scheduled transaction;
  each can be entered now, skipped once, moved, re-filed, given a new amount, memo, frequency or flag, or deleted.
- **Targets.** *Set a target* / *Change target* on a category: an amount each month or each week (dated and
  yearly targets keep their schedule; only the amount changes), or remove it.
- **Transaction edits.** Date, amount, category, memo, cleared and flag.
- **The month's cover.** Opening the app shows the month first (once a day by default; *Settings* has every
  time or never): its name, a painting if you've given it one, and up to five sentences chosen by rule. What
  needs you comes first (money waiting, overspending, purchases to approve, the biggest target), then what the
  everyday group has for the days ahead; anything that's fine is left unsaid. Each sentence opens the page it
  talks about. Page back with ← and a closed month is told in the past tense. Paintings are your own: put
  `01.png` … `12.png` (1620 × 910, white background) in `/home/root/.local/share/ynab/plates/`, with an
  optional `captions.json` (`{"12": "Phainopepla in desert mistletoe"}`; `"01"` or `"1"` both work). With no painting the cover is type only.
- **Reports** (in the strip at the foot), drawn in ink with a little colour:
  *Rain and river* (thirty days of spending falling as rain over the money in checking and cash, paydays as
  green springs), *Strata* (what you own above the ground and owe below it at each month's end, net worth as a
  red thread), *Canal map* (a month's income running down canals to each group, what wasn't spent pooling in
  green; ← → for other months), *Twelve petals* (the year as a rose, a petal a month, income as a green
  outline) and *A year of days* (one dot a day, sized by what it spent; a ring for a day with nothing spent).
  The year behind them is two requests (`/transactions?since_date=` a year back, and `/months`), read at most
  twice a day and kept in the saved copy; Rain and river and the Canal map need nothing extra.

Changes are applied on the page at once and queued in `outbox.json` (kept as two alternating files, so a power
cut mid-write can't lose the queue); they go to YNAB in order and wait there when the tablet is offline.
A move between categories is two writes, since YNAB's API has no single move call. For each, the category
is read fresh once, and the new assigned amount is saved before it's sent, so a retry after a lost reply
sends the same amount again and never moves the money twice. *Change assigned* sends exactly what you typed.
Edits to existing transactions go in one bulk `PATCH /transactions` (one entry per transaction).
A new transaction carries an `import_id` (`RM:` and the change's id), so a retry after a lost reply gets
YNAB's 409 and is never entered twice. A schedule has no such id, so a retry first looks for it. A reconcile
first checks YNAB's cleared balance is still the one you compared with the bank; if something cleared
meanwhile it stops and tells you instead of forcing the difference in. YNAB's API can't set
*last reconciled*, so the tablet remembers when you reconciled there.
Each change remembers which saved copies it has been laid on, so fresh data under a waiting change never shows it twice. If YNAB refuses a change for
good, it's dropped, the other half of a move is put back, the plan is read again, and a line at the top of
the page says what happened until you tap OK.

| Path | What it is |
|---|---|
| `ui/main.qml` | The app: sync, outbox, pages and sheets. Pure QML, no backend |
| `ui/logic.js` | Money, dates, targets in words, delta merging, ledger rows, due/pace, needs-you, registers, year strip, keypad, report numbers |
| `ui/charts.js` | Drawing for the five reports on a QML Canvas |
| `ui/fonts/` | Newsreader (headings), Literata (figures and text), Libre Franklin (labels), all OFL; `harness/add_glyphs.py` adds → ← ✓ ○ ⌫ |
| `harness/` | `test_logic.js` (node), `fake_ynab.py` (a strict stand-in API with made-up sample data that takes writes and can be told to fail), `run.py` + scenarios (offscreen PySide6, taps and screenshots) |
| `build.sh` | Runs the logic tests, builds `resources.rcc` into `../../packages/ynab/files/...` |

**Token.** A YNAB personal access token (YNAB › Account settings › Developer settings). Type it on the first
screen, or from reManager's terminal: `echo YOUR-TOKEN > /home/root/.local/share/ynab/token`. The package makes
that file mode 600. It is only sent to `api.ynab.com`.

**Sync.** On open, when the app comes back to the screen after two minutes, every 15 minutes while open,
and when you tap *Last synced*: the viewed month (always by its date: YNAB's `current` is the UTC month),
accounts, transactions (from the 1st of last month) and scheduled transactions, the last three as delta
requests (`last_knowledge_of_server`). That's 4 of YNAB's 200 requests an hour. After a change only what it
touched is read again: an approval costs 3 requests, a move 5. When YNAB asks the app to slow down (429),
it waits ten minutes unless you tap. Everything is saved to `cache.json` in the same folder, so the app opens
instantly and works offline, but a saved month is only ever shown as itself. `/plans/...` paths (YNAB renamed
budgets to plans in 2026).

Not in the API, so not in the app: hiding, deleting or reordering categories, editing an existing split, closing
accounts, merging payees, setting *last reconciled*, creating a scheduled split.

Test: `node harness/test_logic.js`, then `python3 harness/run.py harness/scenario_folio.py /tmp/out`,
`python3 harness/run.py harness/scenario_offline.py /tmp/out`,
`python3 harness/run.py harness/scenario_review.py /tmp/out` (lost replies, refusals, stale copies, token saves),
`python3 harness/run.py harness/scenario_12.py /tmp/out` (reconcile, add, schedules, targets, edits),
`python3 harness/run.py harness/scenario_reports.py /tmp/out` (the five reports),
`python3 harness/run.py harness/scenario_split.py /tmp/out` (a split, with a lost reply),
`YNAB_COVER=daily python3 harness/run.py harness/scenario_cover.py /tmp/out` (the cover, with a grey placeholder plate) and
`python3 harness/run.py harness/scenario_welcome.py /tmp/out --no-token` (needs PySide6; writes to
`/home/root/.local/share/ynab`, so use a throwaway machine).

**Installing by hand** (from `dist/`, without the package): make the data folder first, or nothing can be saved:
`mkdir -p /home/root/.local/share/ynab && chmod 700 /home/root/.local/share/ynab`. The app says so on screen if it's missing.
