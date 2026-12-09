# Downloading statements

General ask: "Download the last 3 to 12 months as CSV or Excel (not PDF) and attach the files here."
Net banking menus change often; if a step below doesn't match, ask the user what they see.

## Kotak (verified with a real export, Dec 2026)
Net banking or the Kotak app: Accounts → Statement → choose the period → download as CSV.
Columns: Sl. No., Transaction Date, Value Date, Description, Chq /Ref No., Amount, Dr / Cr, Balance, Dr / Cr.
Preset `--bank kotak`. Header block holds name and address above the table; only the table is read.

## ICICI (verified with a real export, Dec 2026)
Net banking (menu path approximate): My Accounts → Bank Accounts → Detailed Statement → choose dates → download as XLS.
The file is a real Excel 97 `.xls` (JasperReports). Columns: S No., Value Date, Transaction Date,
Cheque Number, Transaction Remarks, Withdrawal Amount(INR), Deposit Amount(INR), Balance(INR).
Preset `--bank icici`. Needs `xlrd` for `.xls`. Remarks starting `EBA/` are ICICI Direct trades
(payins, MF purchases, depository charges); `MMT/IMPS/…` are IMPS transfers.

## Axis (verified with a real export, Dec 2026)
Net banking (menu path approximate): Accounts → Statement of account → choose the period → download as CSV.
Columns: Tran Date, CHQNO, PARTICULARS, DR, CR, BAL, SOL.
**The DR and CR columns are swapped in this export** (credits under DR). The parser checks every row
against the running balance and flips direction automatically; `parse_statement.last_info` reports
`swapped_columns: true`. UPI narration: `UPI/P2M|P2A/<ref>/<NAME>/…`; `OUTWARD REM … USD` is a foreign
remittance (often LRS for US stocks: ask the user).

## HDFC (not yet verified)
Expected columns: Date, Narration, Chq./Ref.No., Value Dt, Withdrawal Amt., Deposit Amt., Closing Balance.

## SBI (not yet verified)
Expected columns: Txn Date, Value Date, Description, Ref No./Cheque No., Debit, Credit, Balance.

## Any other bank
`--bank generic` maps columns by header name and checks direction against the balance. If the header
isn't found, read the first 30 rows and map it by hand with `column_map`.
