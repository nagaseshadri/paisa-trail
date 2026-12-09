"""Categorise parsed transactions.

Order: the user's own labels first (their answers to "what is this payee?"),
then the default rules in rules.json, then the fallback (UPI debits to unknown
people under ₹2,000 -> "Small payments to people", other debits -> "Other spending",
credits -> "Other money received").

A label or rule is a dict:
    match     regex tested against the narration (case-insensitive)   or
    payeeKey  the hashed payee key shown in the unknown-payee list   or
    txnId     one transaction (a change made for a single payment on the dashboard)
    category  category name
    kind      income | not_counted | fixed | invested | spend | people
    dir       optional, DEBIT or CREDIT
    min, max  optional amount limits
    name      optional friendly payee name to show instead of the cleaned one
"""
import json
import re
from collections import defaultdict
from pathlib import Path

from parse import clean_payee, payee_key

KINDS = ("income", "not_counted", "fixed", "invested", "spend", "people")
DEFAULT_RULES = Path(__file__).with_name("rules.json")


def load_rules(path=DEFAULT_RULES):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data["rules"], data["fallback"]


def load_labels(path):
    if not path or not Path(path).exists():
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("labels", data if isinstance(data, list) else [])


def _compile(rules):
    out = []
    for r in rules:
        r = dict(r)
        if r.get("kind") not in KINDS:
            raise ValueError(f"Unknown kind {r.get('kind')!r} in rule {r}")
        if r.get("match"):
            r["_rx"] = re.compile(r["match"], re.I)
        out.append(r)
    return out


def _hits(rule, t, key):
    if rule.get("dir") and rule["dir"] != t["type"]:
        return False
    if "min" in rule and t["amount"] < rule["min"]:
        return False
    if "max" in rule and t["amount"] > rule["max"]:
        return False
    if rule.get("txnId"):
        return rule["txnId"] == t.get("txnId")
    if rule.get("payeeKey"):
        return rule["payeeKey"] == key
    return bool(rule.get("_rx") and rule["_rx"].search(t.get("narration", "")))


def categorise(txns, labels=None, rules_path=DEFAULT_RULES):
    rules, fallback = load_rules(rules_path)
    ordered = [("label", r) for r in _compile(labels or [])] + [("rule", r) for r in _compile(rules)]
    for t in txns:
        key = payee_key(t.get("narration", ""))
        t["payeeKey"] = key
        t["payee"] = clean_payee(t.get("narration", "")) or "Unnamed payee"
        for source, r in ordered:
            if _hits(r, t, key):
                t["category"], t["kind"], t["source"] = r["category"], r["kind"], source
                if r.get("name"):
                    t["payee"] = r["name"]
                break
        else:
            if t["type"] == "DEBIT":
                small = fallback["DEBIT_UPI"]
                is_small = t.get("mode") == "UPI" and t["amount"] < small.get("max", float("inf"))
                fb = small if is_small else fallback["DEBIT"]
            else:
                fb = fallback["CREDIT"]
            t["category"], t["kind"], t["source"] = fb["category"], fb["kind"], "fallback"
    return txns


def unknown_payees(txns, top=15):
    """Biggest payees that only reached the fallback, for the user to label."""
    agg = defaultdict(lambda: {"total": 0.0, "count": 0, "type": None, "payee": None, "example": None})
    for t in txns:
        if t.get("source") != "fallback":
            continue
        a = agg[(t["payeeKey"], t["type"])]
        a["total"] += t["amount"]
        a["count"] += 1
        a["type"], a["payee"] = t["type"], t["payee"]
        a["example"] = a["example"] or t.get("transactionTimestamp", "")[:10]
        a["payeeKey"] = t["payeeKey"]
    return sorted(agg.values(), key=lambda a: -a["total"])[:top]
