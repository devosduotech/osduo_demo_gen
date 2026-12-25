# Changelog

## 16.1.1 (unreleased)

- The India `hotel` pack automatically generates a Kamra property, rooms, room types, rate plans, reservations and guest folios when Kamra is installed. Kamra posts charges and payments through its own ledger APIs. The DemoGen registry tracks generated records for removal.

## 16.1.0

- Freezes the RC2 functionality as the initial public version for dedicated ERPNext v16 demo and evaluation sites.
- Includes 25 India packs and US, UAE and Germany Furniture Store localizations, native ERPNext workflows, and backed-up registry-only cleanup.
- Recommends three-month datasets and documents the six-month custom configuration and known limitations.
- Supports Internet-connected demo and trial sites on shared or dedicated Benches. Site authorization remains explicit; outbound isolation is optional. Mutation preflight checks integration capabilities and configuration.
- Scopes out `hrms`, `crm`, `kamra` (Kamra PMS) and `payments` document hooks and class overrides during mutations so those apps can remain installed for manually created demo records; unreviewed companions still block.
- Adds install-time demo-site setup (authorization plus clearing known integration blockers, opt-out via `osduo_demo_gen_auto_configure = 0`) and a repeatable `demo-gen configure` command.

## 1.0.0-rc.2 (development)

- Added multi-level manufacturing, native subcontracting with supplied stock and process loss, scrap receipts, and linked quality inspections.
- Added serial and batch inventory scenarios, stock reconciliation, and ERPNext POS openings, returns, promotions, and consolidation.
- Expanded bidder procurement, project costing and milestone billing, and equipment depreciation and maintenance.
- Added eligible company-shell reuse and a dedicated-site disposal preflight while retaining registry-only deletion and disabled snapshots.

## 1.0.0-rc.1 (development)

- Rebranded the derivative as OSDuo DemoGen; added a fresh-install conflict check and attributed upstream and OSDuo contributions.
- Added a MariaDB site lock, default-off authorization, integration checks, interrupt handling, partial-run outcomes and recovery in CLI and Desk.
- Replaced company-wide deletion with backed-up registry cleanup and conflict previews. Removed automatic snapshot publication and disabled snapshot mutations.
- Added an India catalogue of 25 packs, bounded custom datasets, dependency resolution and previews.
- Added shared CRM pipeline, recipe production, quality, retail replenishment, projects and service scenarios. Updated verification with plan key/dependency and selected industry checks.
- Preserved all 12 inherited golden plans. See [test results](docs/TEST_RESULTS.md) for runtime scope.
