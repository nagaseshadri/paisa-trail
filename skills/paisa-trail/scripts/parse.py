"""Paisa Trail statement parser.

Turns a bank statement (CSV or Excel) into a list of transactions shaped like the
RBI Account Aggregator (ReBIT) DEPOSIT transaction schema:

    txnId, type (CREDIT|DEBIT), mode (UPI|FT|CARD|ATM|CASH|CHEQUE|OTHERS),
    amount, currentBalance, transactionTimestamp, valueDate, narration, reference
    + account (last 4 digits only) and bank.

One header-driven parser handles every bank: it finds the header row, maps the
columns by name, then reads the rows. Bank presets only add extra header names
and narration rules. Narration is kept in memory for categorising and is dropped
before anything is stored (see store.py).
"""
import csv
import hashlib
import re
from datetime import datetime
from pathlib import Path

# Header names seen in Indian bank statements, normalised to lower case.
HEADER_KEYS = {
    "date": ["transaction date", "txn date", "tran date", "trans date", "date", "posting date", "txn posted date"],
    "value_date": ["value date", "value dt", "value_date"],
    "narration": ["description", "narration", "particulars", "transaction remarks", "remarks",
                  "transaction details", "details", "transaction description"],
    "reference": ["chq/ref no.", "chq / ref no.", "chq /ref no.", "chq/ref no", "chqno", "chq./ref.no.", "ref no./cheque no.",
                  "cheque number", "chq no.", "chq no", "cheque no.", "ref no", "reference no", "reference"],
    "debit": ["withdrawal amt.", "withdrawal amount", "withdrawal amount (inr )", "withdrawal amount(inr)",
              "withdrawals", "withdrawal", "debit", "debit amount", "dr amount", "debit amt"],
    "credit": ["deposit amt.", "deposit amount", "deposit amount (inr )", "deposit amount(inr)",
               "deposits", "deposit", "credit", "credit amount", "cr amount", "credit amt"],
    "amount": ["amount", "transaction amount", "amount (inr)", "amount(inr)"],
    "drcr": ["dr/cr", "dr / cr", "cr/dr", "dr/ cr", "debit/credit", "type"],
    "balance": ["balance", "closing balance", "balance (inr )", "balance(inr)", "available balance",
                "running balance"],
}

DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y", "%d %b %Y", "%d-%b-%Y",
                "%d-%b-%y", "%d %b %y", "%Y-%m-%d", "%d.%m.%Y", "%d %B %Y"]
TIME_SUFFIXES = ["", " %H:%M:%S", " %H:%M", " %I:%M %p", " %I:%M:%S %p"]


def _norm(cell):
    return re.sub(r"\s+", " ", str(cell or "")).strip().lower()


def parse_date(value):
    """Return (iso_date, iso_timestamp) or (None, None)."""
    if value is None:
        return None, None
    if isinstance(value, datetime):
        return value.date().isoformat(), value.isoformat(timespec="seconds")
    s = re.sub(r"\s+", " ", str(value)).strip()
    if not s:
        return None, None
    for fmt in DATE_FORMATS:
        for t in TIME_SUFFIXES:
            try:
                d = datetime.strptime(s, fmt + t)
                return d.date().isoformat(), d.isoformat(timespec="seconds")
            except ValueError:
                continue
    return None, None


def parse_amount(value):
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
    s = re.sub(r"[^\d.]", "", s)
    if not s or s == ".":
        return 0.0
    try:
        v = float(s)
    except ValueError:
        return 0.0
    return -v if neg else v


def read_rows(path):
    """Read a CSV, XLSX or XLS file into a list of lists of cells."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl  # pip install openpyxl
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    if ext == ".xls":
        try:
            import xlrd  # pip install xlrd
            book = xlrd.open_workbook(str(p))
            sh = book.sheet_by_index(0)
            rows = []
            for i in range(sh.nrows):
                row = []
                for j, c in enumerate(sh.row(i)):
                    if c.ctype == xlrd.XL_CELL_DATE:
                        row.append(xlrd.xldate.xldate_as_datetime(c.value, book.datemode))
                    else:
                        row.append(c.value)
                rows.append(row)
            return rows
        except ImportError:
            pass
        # Some banks send HTML saved as .xls; fall through to text reading.
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if "<table" in text.lower():
        return _html_rows(text)
    sample = text[:4096]
    delim = "\t" if sample.count("\t") > sample.count(",") else ","
    return list(csv.reader(text.splitlines(), delimiter=delim))


def _html_rows(text):
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, flags=re.S | re.I):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)
        rows.append([re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip() for c in cells])
    return rows


def find_header(rows, extra_keys=None):
    keys = {k: list(v) for k, v in HEADER_KEYS.items()}
    for k, v in (extra_keys or {}).items():
        keys.setdefault(k, [])
        keys[k] = v + keys[k]
    for i, row in enumerate(rows[:80]):
        cells = [_norm(c) for c in row]
        cols = {}
        for key, names in keys.items():
            for j, c in enumerate(cells):
                if j in cols.values():
                    continue
                if c in names:
                    cols[key] = j
                    break
        # "date" can also match the value-date column if only one date column exists
        if "date" not in cols and "value_date" in cols:
            cols["date"] = cols["value_date"]
        has_amount = ("debit" in cols or "credit" in cols) or "amount" in cols
        if "date" in cols and "narration" in cols and has_amount:
            return i, cols
    raise ValueError("Could not find the header row. Expected columns like Date, Description/Narration, "
                     "Withdrawal/Deposit or Amount + Dr/Cr.")


# --- mode detection ------------------------------------------------------------

MODE_RULES = [
    (r"^(UPI|UPIM)/|/UPI/|^UPI-|UPI/", "UPI"),
    (r"^(ATL|ATW)/|\bATM\b|\bNWD\b|\bAWB\b", "ATM"),
    (r"^PCI/|^POS\b|\bPOS/|CARD", "CARD"),
    (r"NEFT|IMPS|RTGS|SENTIMPS|RECD:IMPS|^MB:|^NB:|^IB:|^INB|FUND TRANSFER|\bFT\b", "FT"),
    (r"\bCHQ\b|CHEQUE|CLG", "CHEQUE"),
    (r"CASH DEP|BY CASH|CASH WDL|^CASH", "CASH"),
]


def detect_mode(narration):
    n = (narration or "").upper()
    for rx, mode in MODE_RULES:
        if re.search(rx, n):
            return mode
    return "OTHERS"


# --- payee cleaning ------------------------------------------------------------

# Narration pieces that are channels or codes, never the payee.
SKIP_TOKENS = {"UPI", "UPIM", "P2M", "P2A", "IMPS", "NEFT", "RTGS", "MMT", "EBA", "ACH", "NACH", "BIL",
               "ONL", "CRADJ", "INB", "MB", "IB", "NB", "RECD:IMPS", "REV-UPI", "ATL", "ATW", "PCI", "PCD",
               "ATM-CASH", "ATM-CASH-AXIS", "SB", "MBBPAY", "ECOM PUR", "PUR-REV", "VISA-REFUND", "INF"}
CHANNEL_WORDS = r"(UPI|UPIM|NEFT|IMPS|RTGS|SENTIMPS|RECD|MB|NB|IB|INB|PCI|ATL|ATW|NACH|ACH|DR|CR|TO|FROM|BY|TRANSFER|PAYMENT|PAY|MMT|EBA)"


def _payee_token(narration):
    """The piece of the narration that names the counterparty."""
    s = (narration or "").strip()
    if "/" not in s:
        return s
    parts = [p.strip() for p in s.split("/") if p.strip()]
    for p in parts[:5]:
        up = p.upper()
        if up in SKIP_TOKENS or re.fullmatch(r"[\d\s\-:.+]+", p):
            continue
        if re.fullmatch(r"[A-Z0-9]{10,}", up) and re.search(r"\d{4}", up):
            continue  # reference codes
        return p
    return parts[0] if parts else s


def clean_payee(narration, _for_key=False):
    """Readable payee name with account numbers, UPI IDs and reference numbers removed."""
    cand = _payee_token(narration)
    cand = re.sub(r"\S*@\S*", " ", cand)                 # UPI IDs, e-mails
    cand = re.sub(r"\b\w*\d{4,}\w*\b", " ", cand)       # codes containing account / ref numbers
    cand = re.sub(r"\d+", " ", cand)
    cand = re.sub(r"[^A-Za-z&.' ]+", " ", cand)
    cand = re.sub(r"\s+", " ", cand).strip(" .")
    prev = None
    while prev != cand:
        prev = cand
        cand = re.sub(rf"^{CHANNEL_WORDS}\b[\s.:]*", "", cand, flags=re.I).strip()
    if len(cand) < 2:
        return None
    return cand.upper()[:40] if _for_key else cand.title()[:40]


def payee_identifier(narration):
    """Counterparty token used to group payments (hashed, never stored as-is)."""
    return clean_payee(narration, _for_key=True) or _payee_token(narration).upper()[:40]


def payee_key(narration):
    return hashlib.sha1(payee_identifier(narration).encode()).hexdigest()[:12]


# --- main entry ----------------------------------------------------------------

BANK_PRESETS = {
    # Kotak: Sl. No., Transaction Date, Value Date, Description, Chq / Ref No., Amount, Dr / Cr, Balance, Dr / Cr
    "kotak": {},
    "icici": {"narration": ["transaction remarks"], "debit": ["withdrawal amount (inr )"],
              "credit": ["deposit amount (inr )"], "balance": ["balance (inr )"]},
    "axis": {"date": ["tran date"], "narration": ["particulars"], "debit": ["dr"], "credit": ["cr"],
             "balance": ["bal"]},
    "hdfc": {"narration": ["narration"], "reference": ["chq./ref.no."], "debit": ["withdrawal amt."],
             "credit": ["deposit amt."], "balance": ["closing balance"]},
    "sbi": {"date": ["txn date"], "narration": ["description"], "reference": ["ref no./cheque no."]},
    "generic": {},
}


def parse_statement(path, bank="generic", last4="", column_map=None):
    """Parse one statement file. `column_map` (header name -> field) overrides detection."""
    bank = (bank or "generic").lower()
    rows = read_rows(path)
    extra = {k: [_norm(x) for x in v] for k, v in BANK_PRESETS.get(bank, {}).items()}
    if column_map:
        for field, header in column_map.items():
            extra[field] = [_norm(header)]
    h, cols = find_header(rows, extra)
    out, seen = [], {}
    last4 = re.sub(r"\D", "", str(last4))[-4:]

    def cell(row, key):
        j = cols.get(key)
        return row[j] if j is not None and j < len(row) else None

    for row in rows[h + 1:]:
        if not row or all(c in (None, "") for c in row):
            continue
        date, ts = parse_date(cell(row, "date"))
        if not date:
            continue  # opening balance lines, footers, page breaks
        narration = re.sub(r"\s+", " ", str(cell(row, "narration") or "")).strip()
        if "debit" in cols or "credit" in cols:
            dr, cr = parse_amount(cell(row, "debit")), parse_amount(cell(row, "credit"))
            if dr == 0 and cr == 0:
                continue
            ttype, amount = ("DEBIT", abs(dr)) if dr else ("CREDIT", abs(cr))
        else:
            amt = parse_amount(cell(row, "amount"))
            flag = _norm(cell(row, "drcr"))
            if flag.startswith("cr") or flag == "c" or flag == "credit":
                ttype = "CREDIT"
            elif flag.startswith("dr") or flag == "d" or flag == "debit":
                ttype = "DEBIT"
            else:
                ttype = "DEBIT" if amt < 0 else "CREDIT"
            amount = abs(amt)
            if amount == 0:
                continue
        vdate, _ = parse_date(cell(row, "value_date"))
        bal = cell(row, "balance")
        balance = parse_amount(bal) if bal not in (None, "") else None
        reference = str(cell(row, "reference") or "").strip()
        out.append({
            "txnId": None,
            "type": ttype,
            "mode": detect_mode(narration),
            "amount": round(amount, 2),
            "currentBalance": balance,
            "transactionTimestamp": ts,
            "valueDate": vdate or date,
            "narration": narration,
            "reference": reference,
            "account": last4,
            "bank": bank,
        })
    swapped = fix_direction(out)
    for t in out:
        base = (f"{bank}|{last4}|{t['valueDate']}|{t['type']}|{t['amount']:.2f}|"
                f"{t['narration']}|{t['currentBalance']}|{t['transactionTimestamp']}")
        tid = hashlib.sha1(base.encode()).hexdigest()[:16]
        seen[tid] = seen.get(tid, 0) + 1
        t["txnId"] = tid if seen[tid] == 1 else f"{tid}-{seen[tid]}"
    parse_statement.last_info = {"swapped_columns": swapped, "rows": len(out)}
    return out


def fix_direction(txns):
    """Check debit/credit against the running balance; swap if the columns are mislabelled.

    Some exports (Axis CSV, for one) put credits under "DR" and debits under "CR".
    Returns True if the direction was flipped.
    """
    rows = [t for t in txns if t["currentBalance"] is not None]
    if len(rows) < 3:
        return False
    if rows[0]["valueDate"] > rows[-1]["valueDate"]:
        rows = rows[::-1]  # newest-first statements
    agree = disagree = 0
    for prev, cur in zip(rows, rows[1:]):
        d = round(cur["currentBalance"] - prev["currentBalance"], 2)
        if abs(abs(d) - cur["amount"]) > 0.01:
            continue
        if (d > 0) == (cur["type"] == "CREDIT"):
            agree += 1
        else:
            disagree += 1
    if disagree > agree:
        for t in txns:
            t["type"] = "CREDIT" if t["type"] == "DEBIT" else "DEBIT"
        return True
    return False
