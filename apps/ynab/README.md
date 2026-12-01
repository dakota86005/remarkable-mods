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

Changes are applied on the page at once and queued in `outbox.json`; they go to YNAB in order and wait there
when the tablet is offline. A move between categories is two writes (YNAB's API has no single move call), each a
fresh read of the category followed by setting its new assigned amount, so a change made on the phone in the
meantime is not overwritten.

| Path | What it is |
|---|---|
| `ui/main.qml` | The app: sync, outbox, pages and sheets. Pure QML, no backend |
| `ui/logic.js` | Money, dates, targets in words, delta merging, ledger rows, due/pace, needs-you, registers, year strip, keypad |
| `ui/fonts/` | Newsreader (headings), Literata (figures and text), Libre Franklin (labels), all OFL; `harness/add_glyphs.py` adds → ← ✓ ○ ⌫ |
| `harness/` | `test_logic.js` (node), `fake_ynab.py` (a stand-in API with made-up sample data that takes writes), `run.py` + scenarios (offscreen PySide6, taps and screenshots) |
| `build.sh` | Runs the logic tests, builds `resources.rcc` into `../../packages/ynab/files/...` |

**Token.** A YNAB personal access token (YNAB › Account settings › Developer settings). Type it on the first
screen, or from reManager's terminal: `echo YOUR-TOKEN > /home/root/.local/share/ynab/token`. The package makes
that file mode 600. It is only sent to `api.ynab.com`.

**Sync.** On open, when the app comes back to the screen, every 15 minutes while open, and when you tap *Last
synced*: the viewed month, accounts, transactions (from the 1st of last month) and scheduled transactions, the last
three as delta requests (`last_knowledge_of_server`). About 4 of YNAB's 200 requests an hour, plus one per change
and one when a category page first shows its year. Everything is saved to `cache.json` in the same folder, so the
app opens instantly and works offline. `/plans/...` paths (YNAB renamed budgets to plans in 2026).

Not in the API, so not in the app: hiding, deleting or reordering categories, editing an existing split, closing
accounts, merging payees.

Test: `node harness/test_logic.js`, then `python3 harness/run.py harness/scenario_folio.py /tmp/out`,
`python3 harness/run.py harness/scenario_offline.py /tmp/out` and
`python3 harness/run.py harness/scenario_welcome.py /tmp/out --no-token` (needs PySide6; writes to
`/home/root/.local/share/ynab`, so use a throwaway machine).
