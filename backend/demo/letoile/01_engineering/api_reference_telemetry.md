# Telemetry API reference (short)

`POST https://api.etoilecloud.example/v2/telemetry`

Headers: `Authorization: Bearer <api_key>`.

Body fields:

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| workspace_id | string | yes | Format `ws_` + 8 characters |
| app_id | string | yes | 10 hex characters. Since v4.2 it must belong to workspace_id |
| site_id | string | yes | One per plant |
| readings | array | yes | Max 5,000 readings per batch |
| sent_at | ISO 8601 | yes | Must be within 10 minutes of server time |

Example error since v4.2:

```json
{"error": {"code": "invalid_app", "message": "Unknown app_id 'cc77ea22f8' for workspace 'ws_h4ld3n02'", "status": 400, "details": {"workspace_id": "ws_h4ld3n02", "app_id": "cc77ea22f8"}}}
```
