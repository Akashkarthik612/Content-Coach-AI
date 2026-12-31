# Postmortem INC-0412: API keys rejected after rotation (March 2026)

- Date: 18 March 2026. Duration: 3 h 40 min. Severity: SEV-2.
- Impact: 14 customers got HTTP 400 `key_revoked` after the yearly key rotation. Telemetry was buffered on gateways; no data loss.
- Root cause: rotation script revoked old keys before customers received new ones.
- What helped: the gateway buffer (72 h) meant data could be resent. A single status message from support cut duplicate tickets.
- What hurt: support learned about the cause 2 hours after engineering. Sales was not told; one renewal call happened during the incident.

## Action items

- Post incident summaries in a channel shared by engineering, support and sales. (Done)
- Release notes must list any change to API validation. (Done)
- Support gets a customer-facing template per error code. (Done, see support folder)
