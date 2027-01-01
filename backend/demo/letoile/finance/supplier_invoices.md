# Invoices

Supplier invoices as they arrive. Finance Analyst matches each one to the ledger and the payments run.

| Invoice | Supplier | PO | Amount | Status | Received | Finding |
| --- | --- | --- | --- | --- | --- | --- |
| INV-0087 | Aster Rentals | PO-2608 | 7600 | Possible duplicate | 2026-12-12 | Same supplier, invoice ID and total as the March payment run - paid on Mar 17. |
| INV-0091 | Northline Steel | PO-2611 | 18420 | Matched | 2026-12-12 | Matches PO-2611 and the goods receipt. |
| INV-0093 | Kestrel Foods | PO-2604 | 1240 | Matched | 2026-12-11 | Matches the PO; due Dec 26. |
| INV-0094 | Polar Gas | PO-2599 | 3315 | On hold | 2026-12-11 | Quantity is 15 cylinders over the goods receipt. |
| INV-0095 | Bluegate Print | PO-2613 | 640 | Paid | 2026-12-10 | Paid in the Dec 10 run. |
| INV-0096 | Cobalt Tools | PO-2615 | 2210 | Matched | 2026-12-10 | Matches the PO and the receipt. |
| INV-0097 | Harbor Freight Co. | PO-2617 | 5980 | To review | 2026-12-13 | Arrived overnight; queued for the 22:00 check. |
| INV-0098 | Summit Electrical | PO-2618 | 12750 | To review | 2026-12-13 | Arrived overnight; queued for the 22:00 check. |

---
Source: demo data from AgenticOS (https://github.com/vstorm-co/agenticos), Copyright 2026 Vstorm, Apache License 2.0. Changed: the company was renamed and the data was converted to this format.
