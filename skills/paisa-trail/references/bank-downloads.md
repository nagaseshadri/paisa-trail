# Downloading statements

Status: draft. Steps marked TO VERIFY must be checked against each bank's current
net banking site before launch.

General ask: "Download the last 3–6 months as CSV or Excel (not PDF) and attach the files here."

## Kotak (verified with a real ••9215 export, Dec 2026)
Columns: Sl. No., Transaction Date, Value Date, Description, Chq / Ref No., Amount, Dr / Cr, Balance, Dr / Cr.
Parser preset: `--bank kotak`.

## ICICI — TO VERIFY
Expected columns: S No., Value Date, Transaction Date, Cheque Number, Transaction Remarks,
Withdrawal Amount (INR ), Deposit Amount (INR ), Balance (INR ). Preset: `--bank icici`.

## Axis — TO VERIFY
Expected columns: Tran Date, CHQNO, PARTICULARS, DR, CR, BAL, SOL. Preset: `--bank axis`.

## HDFC — TO VERIFY
Expected columns: Date, Narration, Chq./Ref.No., Value Dt, Withdrawal Amt., Deposit Amt., Closing Balance.

## SBI — TO VERIFY
Expected columns: Txn Date, Value Date, Description, Ref No./Cheque No., Debit, Credit, Balance.

## Any other bank
`--bank generic` maps columns by header name. If the header isn't found, map it by hand
with `column_map`.
