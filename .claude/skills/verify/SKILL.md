---
name: verify
description: Prove a change to grid-report-bot works before calling it done or opening a pull request. Runs the installed gridreport CLI from a scratch folder with the network blocked, checks the report numbers against the reviewed demo, then tries to break it (wrong flag, missing file, not an Excel file, bad date, empty log, a year of data, piping). Use after any change to src/, tests/ or the config. Skip for README-only edits.
user-invocable: true
---

# Verify

1. Run the check (about 15 seconds):
   ```bash
   .venv/bin/python .claude/skills/verify/verify.py            # Linux/macOS
   .venv\Scripts\python .claude\skills\verify\verify.py        # Windows
   ```
   It runs the built `gridreport` entry point, not the source, from a folder outside the repo.
   All network traffic goes to a dead proxy and the Telegram/WhatsApp tokens are removed, so
   nothing can be sent. `--keep DIR` keeps the generated PNG, texts and preview.html.
2. If you changed what the report shows, open the PNG and `preview.html` and look at them at
   phone size. Check for overlapping text and for numbers that do not match the WhatsApp text.
3. If a check fails, fix the cause and run it again from the start. Never loosen a check to make
   it pass. If a reviewed number changes on purpose, say why, and update both `verify.py` and the
   tests with a hand-calculated answer. Every metric change needs such a test.
4. Report the command and its last line (`VERIFY: 15/15 passed`), what you looked at by hand,
   and what you could not test. Never write "should work".

Sending for real (`--send` without `--dry-run`) needs the owner's go-ahead and their own tokens.
Never put real utility data, feeder names or customer data in this repo, its tests or its samples.
