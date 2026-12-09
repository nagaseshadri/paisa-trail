---
name: paisa-trail
description: Turn Indian bank statements (CSV/Excel) into categorised spending and income with a private dashboard. Use when someone asks where their money went, wants to track spending from bank statements, or says "set up Paisa Trail" or "add my statements".
---

# Paisa Trail

Answers "where did my money go?" from the user's own bank statements. Works with any
Indian bank account; no aggregator app needed. Separate from net worth tracking
("what do I have").

## What is stored, and what never is

Stored per transaction: date, amount, debit/credit, payment mode, bank, account
**last 4 digits**, a cleaned payee name, a hashed payee key, category, kind.

Never stored: full account numbers, UPI IDs, reference numbers, the full narration,
statement passwords. `scripts/paisa.py` drops these before writing; keep it that way.

## Flow

### 1. Set up
- Ask which banks and accounts (bank name + last 4 digits only).
- Create the private dashboard artifact from `assets/dashboard.html` (phase 4, not built yet).

### 2. Get statements
- Give the download steps for each bank from `references/bank-downloads.md`. Ask for
  3–6 months, CSV or Excel. If a bank only gives password-protected PDFs, ask the
  user to type the password into the PDF tool themselves; never save it.

### 3. Convert and categorise
For each attached file:
```
python3 scripts/paisa.py import STORE FILE --bank kotak --last4 9215 --labels LABELS
```
- `--bank`: kotak, icici, axis, hdfc, sbi or generic. Unknown layouts use the generic
  header mapper; if it fails, read the first 30 rows, find the header row and map
  columns with `parse_statement(..., column_map={...})`.
- Re-importing an overlapping statement skips transactions already loaded.
- When two or more accounts are loaded, same-amount debit/credit pairs within 2 days
  are marked "Own-account transfer". Show the list and ask the user to confirm.

### 4. Ask about unknown payees
`import` prints the biggest uncategorised payees. Ask about the top 10–15 in one
message, in plain words ("₹48,000 over 6 payments to Barani M — what is this?").
Save each answer as a label in LABELS (`references/labels.md`), then run
`paisa.py relabel STORE --labels LABELS`. Small UPI payments to individuals stay in
"Small payments to people" unless the user says otherwise.

### 5. Show the dashboard
Build it from the Data (dashboard) artifact type when it is offered: upload the stored
transactions as a JSON file (`{"rows": [...]}`, stored fields plus `payeeKey`) and add a
saved-rows source at `data/users/me/paisa/labels` for the user's own category changes.
The page has a period selector (week / month / FY quarter / FY / everything / custom),
compare-with (previous period / same period last year / none / custom), an account
filter, an "include EMI and insurance" toggle, stat tiles, a donut, spending by month,
the ranked category list and the full transaction list.

The user can recategorise any transaction on the page (existing category, or a new one
with what it counts as), for that payment or every payment to the payee. Totals update
at once. Before the next import, read those changes (the saved rows under
`data/users/<id>/paisa/labels`), save them as a JSON list and run
`paisa.py pull CHANGES.json --labels LABELS`, so the next import applies them too.
Default to the most recent period that every loaded account covers.

### 6. Every month
"Add my November statements" → repeat 2–5. Saved labels are reused, so only new
payees are asked about. Offer (once) a monthly reminder as a scheduled task.

## Kinds
| kind | meaning | in "spent" total |
|---|---|---|
| income | work income, rent received, interest, dividends, refunds | no (money in) |
| not_counted | own-account transfers, family transfers, broker payouts | no |
| fixed | loan EMIs, insurance premiums, rent paid | toggle "include EMI & insurance" |
| invested | SIPs, stocks, P2P, PPF/NPS | no (shown as invested) |
| spend | everything bought | yes |
| people | payments to individuals | yes |

Default rules: `scripts/rules.json`. Category list: `references/categories.md`.
Transaction format: `references/schema.md`.

## Net worth log link
If the user also keeps the INDmoney Net Worth Log, offer to write each manual account's
latest balance (from the newest transaction's `currentBalance`) and monthly totals into it.
