#!/usr/bin/env python3
"""Paisa Trail command line.

  paisa.py import  STORE STATEMENT --bank kotak --last4 9215 [--labels LABELS]
  paisa.py relabel STORE --labels LABELS
  paisa.py summary STORE [--json]
  paisa.py unknowns STORE [--top 15]

STORE is a JSON file of stored transactions. Only these fields are kept:
date, timestamp, type, mode, amount, balance, bank, account (last 4), cleaned
payee, payeeKey (a hash), category, kind. Never account numbers, UPI IDs,
reference numbers or the full narration.
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from parse import parse_statement  # noqa: E402
from categorise import categorise, load_labels, unknown_payees  # noqa: E402
from transfers import pair_own_transfers  # noqa: E402

STORED_FIELDS = ("txnId", "type", "mode", "amount", "currentBalance", "transactionTimestamp",
                 "valueDate", "account", "bank", "payee", "payeeKey", "category", "kind",
                 "source", "pairId")


def to_stored(t):
    return {k: t[k] for k in STORED_FIELDS if t.get(k) is not None}


def load_store(path):
    p = Path(path)
    if not p.exists():
        return {"version": 1, "transactions": []}
    return json.loads(p.read_text(encoding="utf-8"))


def save_store(path, store):
    store["transactions"].sort(key=lambda t: (t.get("transactionTimestamp") or t["valueDate"], t["txnId"]))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_import(a):
    store = load_store(a.store)
    have = {t["txnId"] for t in store["transactions"]}
    txns = parse_statement(a.statement, bank=a.bank, last4=a.last4)
    categorise(txns, load_labels(a.labels))
    new = [t for t in txns if t["txnId"] not in have]
    combined = store["transactions"] + new
    pairs = pair_own_transfers(combined, days=a.days)
    store["transactions"] = [to_stored(t) for t in combined]
    save_store(a.store, store)
    dates = sorted(t["valueDate"] for t in txns)
    print(f"Read {len(txns)} transactions from {Path(a.statement).name}"
          + (f" ({dates[0]} to {dates[-1]})" if dates else ""))
    print(f"Added {len(new)}, skipped {len(txns) - len(new)} already loaded.")
    if pairs:
        print(f"\nLikely transfers between your own accounts ({len(pairs)}):")
        for dr, cr in pairs:
            print(f"  {dr['valueDate']}  ₹{dr['amount']:>12,.2f}  {dr['bank']} ••{dr['account']} → "
                  f"{cr['bank']} ••{cr['account']}")
    _print_unknowns(new)


def _print_unknowns(txns, top=15):
    unk = unknown_payees(txns, top)
    if not unk:
        return
    print("\nBiggest payees not yet categorised:")
    for u in unk:
        arrow = "paid to" if u["type"] == "DEBIT" else "received from"
        print(f"  {u['payeeKey']}  ₹{u['total']:>12,.0f}  {u['count']:>3}×  {arrow} {u['payee']}")


def cmd_relabel(a):
    store = load_store(a.store)
    labels = [l for l in load_labels(a.labels) if l.get("payeeKey")]
    by_key = {l["payeeKey"]: l for l in labels}
    changed = 0
    for t in store["transactions"]:
        l = by_key.get(t.get("payeeKey"))
        if not l or t.get("source") == "pair" or (l.get("dir") and l["dir"] != t["type"]):
            continue
        t["category"], t["kind"], t["source"] = l["category"], l["kind"], "label"
        if l.get("name"):
            t["payee"] = l["name"]
        changed += 1
    save_store(a.store, store)
    print(f"Relabelled {changed} transactions.")


def monthly(txns):
    out = defaultdict(lambda: defaultdict(float))
    kind = {}
    for t in txns:
        m = t["valueDate"][:7]
        out[t["category"]][m] += t["amount"] if t["type"] == "CREDIT" else -t["amount"]
        kind[t["category"]] = t["kind"]
    return out, kind


def cmd_summary(a):
    txns = load_store(a.store)["transactions"]
    out, kind = monthly(txns)
    months = sorted({t["valueDate"][:7] for t in txns})
    if a.json:
        print(json.dumps({"months": months, "categories": [
            {"category": c, "kind": kind[c], "byMonth": {m: round(out[c][m], 2) for m in months}}
            for c in out]}, ensure_ascii=False, indent=1))
        return
    order = {k: i for i, k in enumerate(("income", "not_counted", "fixed", "invested", "spend", "people"))}
    print(f"{'kind':12}{'category':42}" + "".join(f"{m:>12}" for m in months) + f"{'total':>13}")
    for c in sorted(out, key=lambda c: (order[kind[c]], sum(out[c].values()))):
        print(f"{kind[c]:12}{c[:41]:42}" + "".join(f"{out[c][m]:>12,.0f}" for m in months)
              + f"{sum(out[c].values()):>13,.0f}")


def cmd_unknowns(a):
    _print_unknowns(load_store(a.store)["transactions"], a.top)


def main(argv=None):
    p = argparse.ArgumentParser(description="Paisa Trail: bank statements → categorised spending")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import")
    i.add_argument("store")
    i.add_argument("statement")
    i.add_argument("--bank", default="generic")
    i.add_argument("--last4", default="")
    i.add_argument("--labels")
    i.add_argument("--days", type=int, default=2, help="max days between the two legs of an own transfer")
    i.set_defaults(fn=cmd_import)
    r = sub.add_parser("relabel")
    r.add_argument("store")
    r.add_argument("--labels", required=True)
    r.set_defaults(fn=cmd_relabel)
    s = sub.add_parser("summary")
    s.add_argument("store")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_summary)
    u = sub.add_parser("unknowns")
    u.add_argument("store")
    u.add_argument("--top", type=int, default=15)
    u.set_defaults(fn=cmd_unknowns)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
