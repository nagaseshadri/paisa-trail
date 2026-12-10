# Paisa Trail

A Claude skill that turns Indian bank statements (CSV/Excel) into categorised spending
and income, with a private dashboard. It answers "where did my money go?" for anyone
with an Indian bank account; no aggregator app needed.

> Status: v0.1.2, in testing. Guide: https://nagarajanseshadri.com/paisa-trail/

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

## Repo layout
```
skills/paisa-trail/
  SKILL.md                 instructions Claude follows
  references/              schema, categories, labels, bank download steps
  scripts/parse.py         statement → transactions (Kotak, ICICI, Axis, HDFC, SBI presets + generic)
  scripts/categorise.py    labels → default rules → fallback
  scripts/transfers.py     own-account transfer and failed-payment reversal pairing
  scripts/paisa.py         CLI: import / relabel / summary / unknowns / pull / export / restore
  scripts/rules.json       default category rules
assets/dashboard.html      dashboard page (Claude Data artifact), also shipped inside the skill zip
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
