# OSDuo DemoGen release notes

## v16.1.1 (unreleased)

The India `hotel` pack now includes [core Kamra PMS demo data](KAMRA_PMS.md)
when Kamra is installed. It creates rooms, room types, rate plans, reservations,
open folios and settled guest invoices. Existing pack plans are unchanged when
Kamra is absent.

## v16.1.0

**Realistic Business Data. Ready for Demonstration.**

Published by OSDuo Tech LLP.

The initial public release version freezes the RC2 scope for **ERPNext v16 demo, trial and test sites**, including Internet-connected servers and shared Benches. It includes [25 India industry packs](INDUSTRY_PACKS.md) and Furniture Store localizations for the United States, United Arab Emirates, and Germany.

### Supported scope

- Native ERPNext CRM, selling, buying, accounting and stock, including RFQs, purchase and sales returns, replenishment, stock reconciliation, and batch and serial scenarios.
- Pack-specific manufacturing and quality, native POS and consolidation, project procurement and costing, assets, and maintenance.
- Deterministic previews, CLI and Desk generation, matching-input recovery, backed-up registry-only removal, retained-company reuse, and guarded disposal.
- Explicit site authorization, integration preflight and scoped email suppression. Outbound isolation is recommended where appropriate, not required. `hrms`, `crm`, `kamra` (Kamra PMS) and `payments` may stay installed: their document hooks and class overrides are scoped out during demo mutations, while HRMS, Frappe CRM and Kamra PMS data generation itself remains deferred.
- Install-time demo-site setup authorizes the site and clears known integration blockers (including GST **Enable API** and enabled HRMS email notifications), with `osduo_demo_gen_auto_configure = 0` to opt out and a re-runnable `demo-gen configure` command.

Start with a **three-month small dataset**. See [Deployment](DEPLOYMENT.md) for the six-month `custom` configuration and required ERPNext settings. Medium, large, and bounded custom options remain available. [Test Results](TEST_RESULTS.md) separates historical RC1/RC2 evidence from final regression checks.

### Known limitations

- HRMS and Frappe CRM data generation are deferred. Core trading modules run together.
- Specialized hotel reservations, housekeeping, calibration, and advanced industry integrations are outside the release scope.
- Secure snapshot creation and restoration are deferred; snapshot operations and automatic snapshot publishing are disabled.
- Full large-dataset and browser-based Desk acceptance, exhaustive shared-master comparison, and distributed database failover are incomplete.

Use a fresh site; production execution, migration from `erpnext_demo_gen`, and co-installation are unsupported. Follow [Installation](INSTALLATION.md) and [Security](SECURITY.md). OSDuo DemoGen preserves GPL-3.0 and acknowledges [thava/erpnext_demo_gen](https://github.com/thava/erpnext_demo_gen) as upstream.
