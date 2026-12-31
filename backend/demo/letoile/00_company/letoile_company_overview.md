# L'Etoile: company overview (internal)

L'Etoile SAS is a fictional industrial IoT company used for Honne AI testing. Every person, customer and number in this folder is invented.

- Headquarters: Lyon, France. Offices: Munich (DACH sales and support), Dubai (Middle East sales).
- Employees: 140.
- Product: EtoileSense vibration and temperature sensors, plus Etoile Cloud, a predictive-maintenance platform. Customers send sensor data to the Etoile Cloud Telemetry API.
- Customers: 61 manufacturers, 438 active sites (week 49, 2026). Markets: France, Germany, Austria, Benelux, UAE.
- Pricing: platform fee per site plus sensors per month. See the sales folder for proposals.

## Teams and people

| Team | Person | Role |
| --- | --- | --- |
| Leadership | Claire Lambert | COO |
| Engineering | Priya Nair | SRE lead, owner of incident response |
| Engineering | Lucas Martin | Backend engineer, Telemetry API |
| Customer Support | Marie Dubois | Support lead, Billing & Payment queue |
| Customer Support | Tom Becker | Technical Support, German-speaking customers |
| Customer Support | Amina Diallo | Cloud Infrastructure queue |
| Sales | Jonas Weber | Account executive, DACH |
| Sales | Alexandre Roux | Account executive, France and Benelux (Lyon) |
| Sales | Leila Haddad | Account executive, Middle East (Dubai) |
| Marketing | Ines Moreau | Content and localization |
| Data | Karim Benali | Data analyst, owner of metric definitions |

## Release calendar

- v4.2 released Monday 7 December 2026, 10:00 CET.
- v4.2.1 hotfix planned Thursday 10 December 2026.

## Offices and revenue (ARR, 1 December 2026)

| Office | Covers | Customers | ARR (EUR) |
| --- | --- | --- | --- |
| Lyon (HQ) | France, Benelux | 29 | 1,950,000 |
| Munich | Germany, Austria | 24 | 2,180,000 |
| Dubai | UAE | 8 | 690,000 |
| Total | | 61 | 4,820,000 |

Infrastructure: Etoile Cloud runs on AWS eu-central-1 (Frankfurt): API Gateway, ECS Fargate service `telemetry-api`, Aurora PostgreSQL, S3, CloudWatch for logs and alarms.
