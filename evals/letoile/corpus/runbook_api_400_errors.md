# Runbook: Telemetry API 400 errors (owner: Priya Nair, SRE)

Use this when a customer or an alert reports HTTP 400 from the Telemetry API.

## Step 1: read the error code

| Code | Meaning | Action |
| --- | --- | --- |
| `invalid_app` | app_id not found for this workspace | Go to step 2 |
| `invalid_payload` | JSON does not match the schema | Send customer the schema link, no escalation |
| `clock_skew` | Timestamp more than 10 minutes off | Customer must fix gateway NTP |
| `key_revoked` | API key was rotated or revoked | Customer creates a new key in the dashboard |

## Step 2: invalid_app

1. Check if the app exists in another workspace of the same customer (admin console, Apps tab). If yes, it is a shared app.
2. Check the latest release notes for changes to app validation.
3. If it is a shared app and a release changed validation, apply the documented workaround and tell support.
4. If the app does not exist anywhere, the customer deleted it or uses a wrong ID. Ask support to request the gateway config.

## Step 3: escalate

Open an incident (INC) if more than 3 customers are affected in 1 hour, or one customer with Enterprise plan is blocked for more than 2 hours.
