# Labels (the user's answers)

Labels are checked before the default rules, first match wins. Keep them in the
user's private store, never in the skill or the repo.

```json
{"labels": [
  {"payeeKey": "a1b2c3d4e5f6", "category": "Home repairs", "kind": "spend", "name": "R Kumar (plumber)"},
  {"match": "CITY CLINIC", "category": "Health (doctor, tests, medicines)", "kind": "spend", "dir": "DEBIT"},
  {"match": "NB:DR PG KOTAK", "min": 100000, "category": "Insurance premiums", "kind": "fixed"}
]}
```

- Prefer `payeeKey` (from the unknown-payee list): it works on stored data without the narration.
- Use `match` (regex on narration) only for patterns across many payees; it applies at import.
- `dir`, `min`, `max` narrow a label; `name` replaces the shown payee name.
- After adding labels run `paisa.py relabel STORE --labels LABELS`.

Category merges made on the dashboard sit beside the labels and are applied after them:

```json
{"labels": [...], "merges": [{"from": "Others", "to": "Other spending"}]}
```

`paisa.py pull CHANGES.json --labels LABELS --merges MERGES.json` writes both from the
dashboard's saved rows. The merge list is replaced each time, so an undone merge goes away.
