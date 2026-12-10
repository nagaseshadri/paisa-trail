# Transaction format

Parsed transactions follow the RBI Account Aggregator (ReBIT) DEPOSIT transaction
schema, plus `account` and `bank`:

| field | example | notes |
|---|---|---|
| txnId | `3f9a0c1b2d4e5f60` | sha1 of bank, last4, date, type, amount, narration, balance (16 hex). `-2`, `-3` added for identical rows in one file. Used to skip duplicates. |
| type | `DEBIT` / `CREDIT` | |
| mode | `UPI`, `FT`, `CARD`, `ATM`, `CASH`, `CHEQUE`, `OTHERS` | from narration prefixes |
| amount | `1230.5` | always positive |
| currentBalance | `208319.5` | balance after the transaction, if the statement has it |
| transactionTimestamp | `2026-09-04T08:05:44` | |
| valueDate | `2026-09-04` | |
| narration | `UPI/ZEPTO MARKETPLACE/…` | **in memory only, never stored** |
| reference | `UPI-6245…` | **in memory only, never stored** |
| account | `1234` | last 4 digits only |
| bank | `kotak` | |

Added by categorising and stored: `payee` (cleaned name, no IDs or numbers),
`payeeKey` (12-hex hash of the counterparty, for grouping and labels), `category`,
`kind`, `source` (`label`, `rule`, `pair`, `fallback`), `pairId` for own transfers.

## Kotak narration prefixes
`UPI/`, `UPIM/` UPI · `NEFT`, `IMPS`, `SentIMPS`, `Recd:IMPS`, `MB:`, `NB:` transfers ·
`NACH-…-DR` / `NACH-…-CR` mandates (SIPs, insurance / dividends) · `ATL/`, `ATW/` ATM ·
`PCI/` card · `Int.Pd` interest · `Ins Debit` loan EMI · `CHRG` charges.
