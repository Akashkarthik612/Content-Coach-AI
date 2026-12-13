# Metric definitions (owner: Karim Benali, Data)

These are the official definitions. Every team must use them in reports.

| Metric | Definition | Source table |
| --- | --- | --- |
| Active site | A customer site that sent at least one telemetry batch in the last 7 days | analytics_core.site_activity |
| Active customer | A customer account with at least one active site | analytics_core.accounts |
| API requests | Calls to the Telemetry API, all endpoints, excluding health checks | analytics_core.api_requests |
| API error rate | (4xx + 5xx responses) / all responses, excluding 429 rate-limit responses | analytics_core.api_requests |
| Ticket volume | Support tickets created in the period, all queues | analytics_core.tickets |
| CSAT | Share of rated tickets scored 4 or 5 out of 5 | analytics_core.tickets |
| Net revenue retention (NRR) | ARR from customers 12 months ago today / their ARR 12 months ago | analytics_core.arr |

Known issue: the Q4 marketing report counts "active customers" as accounts that logged in to the dashboard in the last 30 days. That is not the official definition. Reports must use the definition above.
