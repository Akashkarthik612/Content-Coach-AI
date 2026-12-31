# Release notes: Etoile Cloud v4.2 (internal, engineering)

Released: Monday 7 December 2026, 10:00 CET. Owner: Lucas Martin.

## Changes

1. Telemetry API: `POST /v2/telemetry` now checks that `app_id` belongs to the `workspace_id` in the request. Before v4.2 this check was skipped.
2. Customers who reuse one app across several workspaces (a "shared app") now get HTTP 400 with code `invalid_app` and the message `Unknown app_id '<id>' for workspace '<id>'`.
3. Dashboard: new alert rules editor.
4. Billing: invoices now show the VAT number of the customer entity.

## Known issue

Shared apps are rejected by the new check. About 9 customers use shared apps, most of them with several plants.

- Workaround (support can apply it today): enable the workspace flag `allow_shared_apps` for the customer in the admin console. Takes effect in under 5 minutes. No data is lost; rejected batches can be resent from the customer gateway buffer (it keeps 72 hours).
- Fix: v4.2.1 on Thursday 10 December 2026 links shared apps to all their workspaces automatically.
