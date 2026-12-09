# Labels (the user's answers)

Labels are checked before the default rules, first match wins. Keep them in the
user's private store, never in the skill or the repo.

```json
{"labels": [
  {"payeeKey": "bb5d0400f7db", "category": "Home repairs", "kind": "spend", "name": "Barani M (tiles, grill)"},
  {"match": "SUMMER RAIN", "category": "Health (doctor, tests, medicines)", "kind": "spend", "dir": "DEBIT"},
  {"match": "NB:DR PG KOTAK", "min": 100000, "category": "Insurance premiums", "kind": "fixed"}
]}
```

- Prefer `payeeKey` (from the unknown-payee list): it works on stored data without the narration.
- Use `match` (regex on narration) only for patterns across many payees; it applies at import.
- `dir`, `min`, `max` narrow a label; `name` replaces the shown payee name.
- After adding labels run `paisa.py relabel STORE --labels LABELS`.
