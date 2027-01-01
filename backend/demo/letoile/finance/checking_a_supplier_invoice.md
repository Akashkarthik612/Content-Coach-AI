# Checking a supplier invoice

Use this before an invoice is paid.

1. Find the invoice in the Invoices table and read its supplier, amount and date.
2. Look for a payment to the same supplier with the same amount in the last 90 days.
3. If one exists, flag the invoice as a possible duplicate and say which payment it matches.
4. Otherwise compare each line with the purchase order; a difference over 2% goes to Finance.
5. Never approve or pay an invoice yourself.

---
Source: demo data from AgenticOS (https://github.com/vstorm-co/agenticos), Copyright 2026 Vstorm, Apache License 2.0. Changed: the company was renamed and the data was converted to this format.
