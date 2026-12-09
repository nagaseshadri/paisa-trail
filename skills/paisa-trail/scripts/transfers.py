"""Find money moved between the user's own accounts.

A DEBIT in one account and a CREDIT of the same amount in another of the user's
accounts within `days` days is a likely own-account transfer. Pairs are marked
category "Own-account transfer", kind "not_counted", source "pair", and listed
so the user can confirm them (a ₹5,000 rent credit can coincide with a ₹5,000
payment elsewhere).
"""
from datetime import date


def _d(t):
    return date.fromisoformat((t.get("transactionTimestamp") or t["valueDate"])[:10])


def pair_own_transfers(txns, days=2):
    accounts = {(t["bank"], t["account"]) for t in txns}
    if len(accounts) < 2:
        return []
    # Only uncategorised items, or ones a rule already called an own transfer, can pair.
    def eligible(t):
        return t.get("source") == "fallback" or (
            t.get("source") == "rule" and t.get("category") == "Own-account transfer")

    credits = [t for t in txns if t["type"] == "CREDIT" and eligible(t)]
    used, pairs = set(), []
    for dr in sorted((t for t in txns if t["type"] == "DEBIT"), key=_d):
        if not eligible(dr):
            continue
        best = None
        for cr in credits:
            if cr["txnId"] in used or (cr["bank"], cr["account"]) == (dr["bank"], dr["account"]):
                continue
            if abs(cr["amount"] - dr["amount"]) > 0.005:
                continue
            gap = abs((_d(cr) - _d(dr)).days)
            if gap <= days and (best is None or gap < best[0]):
                best = (gap, cr)
        if best:
            cr = best[1]
            used.add(cr["txnId"])
            for t in (dr, cr):
                t["category"], t["kind"], t["source"] = "Own-account transfer", "not_counted", "pair"
                t["pairId"] = f"{dr['txnId']}:{cr['txnId']}"
            pairs.append((dr, cr))
    return pairs
