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
    # Uncategorised items, or ones already called an own transfer, can pair.
    # At least one leg must be uncategorised, otherwise there is nothing new to learn.
    def eligible(t):
        return not t.get("pairId") and (
            t.get("source") == "fallback" or t.get("category") == "Own-account transfer")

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
            new = "fallback" in (dr.get("source"), cr.get("source"))
            for t in (dr, cr):
                if new:
                    t["category"], t["kind"], t["source"] = "Own-account transfer", "not_counted", "pair"
                t["pairId"] = f"{dr['txnId']}:{cr['txnId']}"
            if new:  # both legs already labelled: pair silently, nothing to confirm
                pairs.append((dr, cr))
    return pairs


# ---------------------------------------------------------------------------
# Failed payments that the bank reversed
# ---------------------------------------------------------------------------
import re

# Credits that undo an earlier debit in the same account: REV-UPI/…, REV:IMPS …,
# PUR-REV (card purchase reversed), UPI CRADJ (UPI credit adjustment), "TXN FAILED".
REVERSAL = re.compile(r"^(REV[-:/ ]|PUR-REV|UPI[_/]CRADJ)|\bTXN FAILED\b|\bREVERSAL\b", re.I)
_NUM = re.compile(r"\d{9,}")


def is_reversal(t):
    return t["type"] == "CREDIT" and bool(REVERSAL.search(t.get("narration") or ""))


def pair_reversals(txns, days=10):
    """Pair each reversal credit with the debit it undoes and take both out of the totals.

    The debit is in the same account, for the same amount, on the same day or up to `days`
    days before. A shared reference number (9+ digits) in the two narrations wins over the
    nearest date. Both legs become "Reversed payment", kind "not_counted", source "pair".
    A reversal whose debit is not loaded (before the first statement) is marked alone.
    Only narrations of newly read rows are needed: stored debits match on amount and date.
    Returns the list of (debit, credit or None) pairs made.
    """
    def nums(t):
        return set(_NUM.findall((t.get("narration") or "") + " " + (t.get("reference") or "")))

    taken = {t["txnId"] for t in txns if str(t.get("pairId", "")).startswith("rev:")}
    debits = [t for t in txns if t["type"] == "DEBIT"]
    out = []
    for cr in sorted((t for t in txns if is_reversal(t)), key=_d):
        if cr["txnId"] in taken:
            continue
        refs, best = nums(cr), None
        for dr in debits:
            if dr["txnId"] in taken or (dr["bank"], dr["account"]) != (cr["bank"], cr["account"]):
                continue
            if abs(dr["amount"] - cr["amount"]) > 0.005:
                continue
            gap = (_d(cr) - _d(dr)).days
            if not 0 <= gap <= days:
                continue
            score = (0 if refs & nums(dr) else 1, gap)
            if best is None or score < best[0]:
                best = (score, dr)
        dr = best[1] if best else None
        legs = [cr] if dr is None else [dr, cr]
        pid = "rev:" + ":".join(t["txnId"] for t in legs)
        for t in legs:
            t["category"], t["kind"], t["source"], t["pairId"] = "Reversed payment", "not_counted", "pair", pid
            taken.add(t["txnId"])
        out.append((dr, cr))
    return out
