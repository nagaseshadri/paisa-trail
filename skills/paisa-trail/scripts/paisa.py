#!/usr/bin/env python3
"""Paisa Trail command line.

  paisa.py import  STORE STATEMENT --bank kotak --last4 1234 [--labels LABELS]
  paisa.py relabel STORE --labels LABELS
  paisa.py summary STORE [--json]
  paisa.py unknowns STORE [--top 15]
  paisa.py pull CHANGES.json --labels LABELS [--merges MERGES.json]   (changes made on the dashboard)
  paisa.py export STORE OUT.json                 (rows file for the dashboard)
  paisa.py restore ROWS.json STORE               (rebuild STORE from the dashboard's rows file)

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
from transfers import pair_own_transfers, pair_reversals  # noqa: E402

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


def load_merges(path):
    """Category merges saved in the labels file: {"merges": [{"from": "Others", "to": "Other spending"}]}."""
    if not path or not Path(path).exists():
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("merges", []) if isinstance(data, dict) else []


def apply_merges(txns, merges):
    """Rename merged categories; the kind follows the target category where it exists."""
    m = {str(x["from"]): str(x["to"]) for x in merges if x.get("from") and x.get("to") and x["from"] != x["to"]}
    if not m:
        return 0

    def final(c):
        for _ in range(10):
            if c not in m:
                break
            c = m[c]
        return c
    kinds = {}
    for t in txns:
        if t["category"] not in m:
            kinds.setdefault(t["category"], t["kind"])
    n = 0
    for t in txns:
        if t["category"] in m:
            to = final(t["category"])
            t["category"], t["kind"] = to, kinds.get(to, t["kind"])
            n += 1
    return n


def cmd_import(a):
    store = load_store(a.store)
    have = {t["txnId"] for t in store["transactions"]}
    txns = parse_statement(a.statement, bank=a.bank, last4=a.last4)
    categorise(txns, load_labels(a.labels))
    new = [t for t in txns if t["txnId"] not in have]
    combined = store["transactions"] + new
    reversed_ = pair_reversals(combined)
    pairs = pair_own_transfers(combined, days=a.days)
    apply_merges(combined, load_merges(a.labels))
    store["transactions"] = [to_stored(t) for t in combined]
    save_store(a.store, store)
    dates = sorted(t["valueDate"] for t in txns)
    print(f"Read {len(txns)} transactions from {Path(a.statement).name}"
          + (f" ({dates[0]} to {dates[-1]})" if dates else ""))
    print(f"Added {len(new)}, skipped {len(txns) - len(new)} already loaded.")
    if reversed_:
        print(f"\nFailed payments the bank reversed ({len(reversed_)}), left out of the totals:")
        for dr, cr in reversed_:
            print(f"  {cr['valueDate']}  ₹{cr['amount']:>12,.2f}  {cr['bank']} ••{cr['account']}  "
                  + ((dr.get('payee') or '') if dr else '(original payment not loaded)'))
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
    apply_merges(store["transactions"], load_merges(a.labels))
    save_store(a.store, store)
    print(f"Relabelled {changed} transactions.")


def cmd_pull(a):
    """Merge category changes made on the dashboard into the labels file.

    Input: a JSON list of the dashboard's saved changes, each with id ("p-<payeeKey>" or
    "t-<txnId>"), category, kind and dir. Dashboard changes go first, so they win.
    """
    changes = json.loads(Path(a.changes).read_text(encoding="utf-8"))
    if isinstance(changes, dict):
        changes = changes.get("rows") or changes.get("labels") or []
    lp = Path(a.labels)
    data = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {"labels": []}
    labels = data.setdefault("labels", [])
    keyed = {(l.get("payeeKey"), l.get("txnId")): l for l in labels if l.get("payeeKey") or l.get("txnId")}
    new = []
    for c in changes:
        cid = str(c.get("id", ""))
        if not c.get("category") or not cid[:2] in ("p-", "t-"):
            continue
        lab = {"category": c["category"], "kind": c.get("kind", "spend"), "from": "dashboard"}
        if c.get("dir"):
            lab["dir"] = c["dir"]
        if c.get("payee"):
            lab["name"] = c["payee"]
        k = (cid[2:], None) if cid.startswith("p-") else (None, cid[2:])
        lab["payeeKey" if cid.startswith("p-") else "txnId"] = cid[2:]
        if k in keyed:
            keyed[k].update(lab)
        else:
            new.append(lab)
    data["labels"] = new + labels
    if a.merges:  # the dashboard's merge list is the source of truth: replace, so undone merges go away
        docs = json.loads(Path(a.merges).read_text(encoding="utf-8"))
        if isinstance(docs, dict):
            docs = docs.get("rows") or docs.get("merges") or []
        data["merges"] = [{"from": d["from"], "to": d["to"]} for d in docs if d.get("from") and d.get("to")]
        print(f"Saved {len(data['merges'])} category merges.")
    lp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Merged {len(changes)} dashboard changes ({len(new)} new labels) into {lp.name}.")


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


def cmd_export(a):
    """Write the dashboard's rows file: {"rows": [...]} with stored fields, date = valueDate."""
    rows = []
    for t in load_store(a.store)["transactions"]:
        r = {"txnId": t["txnId"], "date": t["valueDate"], "type": t["type"], "mode": t.get("mode"),
             "amount": t["amount"], "bank": t["bank"], "account": t["account"],
             "payee": t.get("payee") or "Unnamed payee", "payeeKey": t.get("payeeKey"),
             "category": t["category"], "kind": t["kind"], "source": t.get("source")}
        if t.get("currentBalance") is not None:
            r["balance"] = t["currentBalance"]
        if t.get("pairId"):
            r["pairId"] = t["pairId"]
        rows.append(r)
    Path(a.out).write_text(json.dumps({"rows": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {a.out}")


def cmd_restore(a):
    """Rebuild a store from the dashboard's rows file, so a new chat can carry on without local files."""
    data = json.loads(Path(a.rows).read_text(encoding="utf-8"))
    rows = data.get("rows", data) if isinstance(data, dict) else data
    store = load_store(a.store)
    have = {t["txnId"] for t in store["transactions"]}
    added = 0
    for r in rows:
        if r.get("txnId") in have:
            continue
        t = {"txnId": r["txnId"], "type": r["type"], "mode": r.get("mode"), "amount": float(r["amount"]),
             "currentBalance": r.get("balance"), "valueDate": r["date"], "account": str(r["account"]),
             "bank": r["bank"], "payee": r.get("payee"), "payeeKey": r.get("payeeKey"),
             "category": r["category"], "kind": r["kind"], "source": r.get("source"), "pairId": r.get("pairId")}
        store["transactions"].append(to_stored(t))
        added += 1
    save_store(a.store, store)
    print(f"Restored {added} transactions into {a.store}.")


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
    pl = sub.add_parser("pull", help="merge dashboard category changes into the labels file")
    pl.add_argument("changes")
    pl.add_argument("--labels", required=True)
    pl.add_argument("--merges", help="the dashboard's saved merges (JSON list of {from, to})")
    pl.set_defaults(fn=cmd_pull)
    ex = sub.add_parser("export", help="rows file for the dashboard")
    ex.add_argument("store")
    ex.add_argument("out")
    ex.set_defaults(fn=cmd_export)
    rs = sub.add_parser("restore", help="rebuild STORE from the dashboard's rows file")
    rs.add_argument("rows")
    rs.add_argument("store")
    rs.set_defaults(fn=cmd_restore)
    u = sub.add_parser("unknowns")
    u.add_argument("store")
    u.add_argument("--top", type=int, default=15)
    u.set_defaults(fn=cmd_unknowns)
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
