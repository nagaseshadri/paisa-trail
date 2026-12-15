# Paisa Trail

A Claude skill that turns Indian bank statements (CSV/Excel) into categorised spending
and income, with a private dashboard. It answers "where did my money go?" for anyone
with an Indian bank account; no aggregator app needed.

> Status: v0.1.7, in testing. Guide: https://nagarajanseshadri.com/paisa-trail/

## What it does
1. You download 3–6 months of statements from net banking and attach them.
2. Claude converts each one into a standard transaction list (shaped like the RBI
   Account Aggregator deposit schema), skips duplicates and spots transfers between
   your own accounts.
3. Known merchants are categorised automatically; Claude asks you about the biggest
   unknown payees once and remembers your answers.
4. A private dashboard shows spending by category, compared across weeks, months,
   quarters, years or custom dates.

## Privacy
Stored: date, amount, category, cleaned payee name, account last 4 digits.
Never stored: account numbers, UPI IDs, reference numbers, full narration, statement passwords.

Your statements are read in your own Claude chat, and the results are kept in a dashboard
in your own Claude account. The author never receives them.
They stay there until you delete the dashboard.

## What it connects to
- **Version check:** once per chat, before setup or an import, Claude reads
  `https://nagarajanseshadri.com/paisa-trail/version.json`. The request carries the skill's
  version number and a few random digits that avoid a cached copy. It tells you about new
  versions and lets the author count uses. No names, statements, amounts or other personal
  data are sent. The site keeps only a daily total per version, with no IP addresses, and
  keeps those totals with no end date.
- **Python readers:** Claude installs `xlrd` and `openpyxl` from PyPI in its own workspace,
  to open Excel statements.
- **Feedback link:** the dashboard footer links to the guide page. It opens only if you click it.

Paisa Trail is for information only. It is not financial or tax advice, it never moves
money, and it never asks for net banking logins. Check the categories before relying on
the totals.

## Help
Email hello@nagarajanseshadri.com or use the feedback form on the
[guide page](https://nagarajanseshadri.com/paisa-trail/#feedback). Please don't send statements.

## Repo layout
```
skills/paisa-trail/
  SKILL.md                 instructions Claude follows
  references/              schema, categories, labels, bank download steps
  assets/dashboard.html    dashboard page (Claude Data artifact)
  assets/look.json         dashboard colours
  scripts/parse.py         statement → transactions (Kotak, ICICI, Axis, HDFC, SBI presets + generic)
  scripts/categorise.py    labels → default rules → fallback
  scripts/transfers.py     own-account transfer and failed-payment reversal pairing
  scripts/paisa.py         CLI: import / relabel / summary / unknowns / pull / export / restore
  scripts/rules.json       default category rules
assets/favicon.svg         logo
.claude-plugin/plugin.json plugin details for the Claude directory
tests/                     synthetic statements + tests
build.py                   builds dist/paisa-trail.zip
```

## Develop
```
python3 tests/test_pipeline.py
python3 skills/paisa-trail/scripts/paisa.py import data/store.json statement.csv --bank kotak --last4 1234
python3 skills/paisa-trail/scripts/paisa.py summary data/store.json
python3 build.py
```
Real statements, stores and personal labels go in `private/` or `data/`, which are git-ignored.

## Licence
MIT
