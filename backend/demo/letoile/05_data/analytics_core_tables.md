# analytics_core tables (data dictionary)

| Table | Grain | Key columns |
| --- | --- | --- |
| site_activity | one row per site per day | site_id, account_id, batches_received, last_batch_at |
| accounts | one row per customer account | account_id, name, plan, country, owner |
| api_requests | one row per hour per endpoint per status code | hour, endpoint, status_code, error_code, count |
| tickets | one row per ticket | ticket_id, account_id, created_at, queue, rating |
| arr | one row per account per month | account_id, month, arr_eur |

Note for Honne V1 testing: agents read this dictionary and the weekly snapshot as documents. They do not query the database directly.
