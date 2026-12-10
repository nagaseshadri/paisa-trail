"""Run with:  python3 -m pytest tests   (or  python3 tests/test_pipeline.py)"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/paisa-trail/scripts"))
FIX = ROOT / "tests/fixtures"

from parse import parse_statement, clean_payee  # noqa: E402
from categorise import categorise  # noqa: E402
import paisa  # noqa: E402


def test_kotak_parse():
    t = parse_statement(FIX / "kotak_sample.csv", bank="kotak", last4="XXXX1234")
    assert len(t) == 12
    assert t[0]["type"] == "CREDIT" and t[0]["amount"] == 200000.0
    assert t[0]["transactionTimestamp"] == "2026-09-01T09:12:01"
    assert t[2]["mode"] == "UPI" and t[7]["mode"] == "ATM" and t[8]["mode"] == "FT"
    assert t[0]["account"] == "1234"
    assert len({x["txnId"] for x in t}) == 12


def test_categories():
    t = categorise(parse_statement(FIX / "kotak_sample.csv", bank="kotak", last4="1234"))
    cat = [x["category"] for x in t]
    assert cat[0] == "Work income"
    assert cat[1] == "Loan EMI"
    assert cat[2] == "Food delivery & eating out"
    assert cat[3] == "Groceries & daily needs"
    assert cat[4] == "SIPs & mutual funds"
    assert cat[5] == cat[6] == "Small payments to people"
    assert t[5]["payeeKey"] == t[6]["payeeKey"]
    assert cat[7] == "Cash (ATM)"
    assert cat[10] == "Interest"
    assert cat[11] == "Bank charges"


def test_labels_win():
    labels = [{"match": "9999988888@ybl", "category": "Rent received", "kind": "income", "dir": "CREDIT"}]
    t = categorise(parse_statement(FIX / "kotak_sample.csv", bank="kotak", last4="1234"), labels)
    assert t[9]["category"] == "Rent received" and t[9]["source"] == "label"


def test_axis_swapped_columns():
    t = parse_statement(FIX / "axis_swapped_sample.csv", bank="axis", last4="0000")
    assert parse_statement.last_info["swapped_columns"] is True
    assert [x["type"] for x in t] == ["CREDIT", "DEBIT", "DEBIT", "CREDIT"]
    assert clean_payee(t[1]["narration"]) == "Tanishq Adr"
    cat = [x["category"] for x in categorise(t)]
    assert cat[2] == "Insurance premiums" and cat[3] == "Interest"


def test_payee_has_no_ids():
    assert clean_payee("UPI/9999988888@ybl/624500000006/rent") is None
    assert clean_payee("UPI/ZEPTO MARKETPLACE/624500000002/Groceries") == "Zepto Marketplace"


def test_import_dedupe_pairs_and_privacy():
    with tempfile.TemporaryDirectory() as d:
        store = Path(d) / "store.json"
        paisa.main(["import", str(store), str(FIX / "kotak_sample.csv"), "--bank", "kotak", "--last4", "1234"])
        paisa.main(["import", str(store), str(FIX / "kotak_sample.csv"), "--bank", "kotak", "--last4", "1234"])
        paisa.main(["import", str(store), str(FIX / "icici_like_sample.csv"), "--bank", "icici", "--last4", "5678"])
        data = json.loads(store.read_text())
        txns = data["transactions"]
        assert len(txns) == 15  # 12 Kotak (second import skipped) + 3 ICICI
        own = [x for x in txns if x["category"] == "Own-account transfer"]
        assert len(own) == 2 and own[0]["pairId"] == own[1]["pairId"]
        raw = store.read_text()
        assert "@ybl" not in raw and "624500000006" not in raw and "narration" not in raw
        icici = {x["category"] for x in txns if x["bank"] == "icici"}
        assert {"Shopping", "Electricity"} <= icici


def test_pull_dashboard_changes():
    with tempfile.TemporaryDirectory() as d:
        t = categorise(parse_statement(FIX / "kotak_sample.csv", bank="kotak", last4="1234"))
        ch = Path(d) / "changes.json"
        lab = Path(d) / "labels.json"
        ch.write_text(json.dumps([
            {"id": "p-" + t[5]["payeeKey"], "category": "Tea stall", "kind": "spend", "dir": "DEBIT"},
            {"id": "t-" + t[2]["txnId"], "category": "Party food", "kind": "spend", "dir": "DEBIT"}]))
        paisa.main(["pull", str(ch), "--labels", str(lab)])
        t2 = categorise(parse_statement(FIX / "kotak_sample.csv", bank="kotak", last4="1234"), json.loads(lab.read_text())["labels"])
        assert t2[5]["category"] == t2[6]["category"] == "Tea stall"
        assert t2[2]["category"] == "Party food" and t2[3]["category"] == "Groceries & daily needs"




def test_reversal_pairs_with_original():
    from transfers import pair_reversals
    base = {"bank": "kotak", "account": "1234", "mode": "UPI"}
    t = [
        dict(base, txnId="a", type="DEBIT", amount=5000.0, valueDate="2025-04-24",
             narration="UPI/Mr Elango/548024507277/UPI", category="Other spending", kind="spend"),
        dict(base, txnId="b", type="CREDIT", amount=5000.0, valueDate="2025-04-24",
             narration="REV-UPI/Mr Elango/548024507277/", category="Refunds & cashback", kind="income"),
        dict(base, txnId="c", type="DEBIT", amount=5000.0, valueDate="2025-04-24",
             narration="UPI/Someone Else/111111111111/UPI", category="Other spending", kind="spend"),
        dict(base, txnId="d", type="CREDIT", amount=96.38, valueDate="2025-10-27",
             narration="PUR-REV//271025/10:21", category="Refunds & cashback", kind="income"),
        dict(base, txnId="e", type="CREDIT", amount=868.5, valueDate="2025-10-08",
             narration="UPI/BPCL BILLDESK/101654754826/Online Refund", category="Refunds & cashback", kind="income"),
    ]
    pairs = pair_reversals(t)
    by = {x["txnId"]: x for x in t}
    assert by["a"]["category"] == by["b"]["category"] == "Reversed payment"   # shared ref wins
    assert by["a"]["kind"] == "not_counted" and by["a"]["pairId"] == by["b"]["pairId"]
    assert by["c"]["category"] == "Other spending"                            # untouched
    assert by["d"]["category"] == "Reversed payment" and len(pairs) == 2      # original not loaded
    assert by["e"]["category"] == "Refunds & cashback"                        # a real refund stays


def test_merges_pull_and_export():
    d = Path(tempfile.mkdtemp())
    labels = d / "labels.json"
    labels.write_text(json.dumps({"labels": []}))
    (d / "changes.json").write_text("[]")
    (d / "merges.json").write_text(json.dumps([
        {"id": "m-1", "from": "Groceries & daily needs", "to": "Food at home"},
        {"id": "k-1", "keep": "A|B"}]))
    paisa.main(["pull", str(d / "changes.json"), "--labels", str(labels), "--merges", str(d / "merges.json")])
    assert json.loads(labels.read_text())["merges"] == [{"from": "Groceries & daily needs", "to": "Food at home"}]
    store = d / "store.json"
    paisa.main(["import", str(store), str(FIX / "kotak_sample.csv"), "--bank", "kotak", "--last4", "1234",
                "--labels", str(labels)])
    cats = {t["category"] for t in json.loads(store.read_text())["transactions"]}
    assert "Groceries & daily needs" not in cats
    assert "Food at home" in cats
    out = d / "rows.json"
    paisa.main(["export", str(store), str(out)])
    rows = json.loads(out.read_text())["rows"]
    assert rows and all("date" in r and "payeeKey" in r for r in rows)
    assert not any("narration" in r or "reference" in r for r in rows)
    back = d / "back.json"
    paisa.main(["restore", str(out), str(back)])
    paisa.main(["import", str(back), str(FIX / "kotak_sample.csv"), "--bank", "kotak", "--last4", "1234",
                "--labels", str(labels)])
    assert len(json.loads(back.read_text())["transactions"]) == len(rows)   # nothing imported twice


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
