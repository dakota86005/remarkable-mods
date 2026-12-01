# YNAB (AppLoad app)

Your YNAB plan on the tablet. Version 1.0 reads everything and changes nothing: the Plan (Ready to Assign,
every category's Available with YNAB's colours, targets and notes, other months), To approve (new bank imports
waiting for you), and Accounts with their registers. Approving, assigning and editing come in 1.1.

| Path | What it is |
|---|---|
| `ui/main.qml` | The app: sync, saved copy, screens. Pure QML, no backend |
| `ui/logic.js` | Money, dates, targets in words, merging YNAB's delta responses, list building and paging |
| `harness/` | `test_logic.js` (node), `fake_ynab.py` (a stand-in API with made-up sample data), `run.py` + scenarios (offscreen PySide6, taps and screenshots) |
| `build.sh` | Runs the logic tests, builds `resources.rcc` into `../../packages/ynab/files/...` |

**Token.** A YNAB personal access token (YNAB › Account settings › Developer settings). Type it on the first
screen, or from reManager's terminal: `echo YOUR-TOKEN > /home/root/.local/share/ynab/token`. The package makes
that file mode 600. It is only sent to `api.ynab.com`.

**Sync.** On open, when the app comes back to the screen, every 15 minutes while open, and on Refresh: the viewed
month, accounts and transactions (from the 1st of last month), the last two as delta requests
(`last_knowledge_of_server`). About 3 of YNAB's 200 requests an hour. Everything is saved to `cache.json`
in the same folder, so the app opens instantly and works offline. `/plans/...` paths (YNAB renamed budgets to plans in 2026).

**Colours.** Gallery 3 colour only where YNAB uses colour: green (money available), ochre (a target still needs
money, things to approve), red (overspent), flag colours. Everything else is ink and grays.

Test: `node harness/test_logic.js`, then `python3 harness/run.py harness/scenario_tour.py /tmp/out` and
`python3 harness/run.py harness/scenario_welcome.py /tmp/out --no-token` (needs PySide6; writes to
`/home/root/.local/share/ynab`, so use a throwaway machine).
