# OSDuo DemoGen

OSDuo DemoGen generates fictional ERPNext datasets for demonstrations, evaluation, training and testing. It targets Frappe and ERPNext v16, with India Compliance for INR/GST datasets. It is a GPL-3.0 derivative of [Thava Alagu’s ERPNext Demo Generator](https://github.com/thava/erpnext_demo_gen), maintained by OSDuo Tech LLP. See [NOTICE](NOTICE) and [license.txt](license.txt).

**`v1.0.0-rc.1` development branch — internal acceptance only.** See the [implementation status](docs/IMPLEMENTATION_STATUS.md) and [test results](docs/TEST_RESULTS.md) for the tested scope and open requirements.

## Quick start

Use a fresh, dedicated v16 demo site. Complete ERPNext setup and apply the outbound network controls in [Security](docs/SECURITY.md) before authorizing the site. The app detects installations of the upstream app and refuses to reuse its registry.

```sh
bench get-app --branch feature/osduo-demogen-v1 https://github.com/devosduotech/osduo_demo_gen.git
bench --site demo.localhost install-app osduo_demo_gen
bench --site demo.localhost set-config -p osduo_demo_gen_egress_isolated 1
bench --site demo.localhost set-config -p osduo_demo_gen_enabled 1

bench --site demo.localhost demo-gen list-packs
bench --site demo.localhost demo-gen preview --country IN --pack furniture_store --size small --seed 1 --end-date 2026-11-08
bench --site demo.localhost demo-gen install --country IN --pack furniture_store --size small --seed 1 --end-date 2026-11-08
bench --site demo.localhost demo-gen verify
bench --site demo.localhost demo-gen uninstall --preview
bench --site demo.localhost demo-gen uninstall
```

For Desk, sign in as a System Manager and open **OSDuo DemoGen** (`/desk/demo-gen`). A long-queue worker is required for jobs started from Desk. The database coordinator also reports active CLI operations in Desk. Retry generation with the same inputs or use **Resume generation**; use the original explicit end date for a CLI retry.

Small, medium and large cover approximately 3, 12 and 24 months. Custom datasets support bounded volumes; see the [User Guide](docs/USER_GUIDE.md). The catalogue includes 25 India profiles and three additional Furniture Store localizations. The new packs use shared industry workflows; supported scenarios and exclusions are listed in [Industry Packs](docs/INDUSTRY_PACKS.md).

Cleanup backs up the database, removes eligible registry-owned records and restores the previous default company. It reports conflicts and retains the demo company shell and implicit company setup. Snapshot build/restore and automatic snapshot publishing are disabled for this candidate.

## Documentation

- [Installation](docs/INSTALLATION.md), [User Guide](docs/USER_GUIDE.md), [Deployment](docs/DEPLOYMENT.md)
- [Requirements](docs/SRS.md), [Architecture](docs/ARCHITECTURE.md), [Developer Guide](docs/DEVELOPER_GUIDE.md)
- [Security](docs/SECURITY.md), [Acceptance Tests](docs/ACCEPTANCE_TESTS.md), [Baseline Validation](docs/BASELINE_VALIDATION.md)
- [Release Notes](docs/RELEASE_NOTES.md), [Changelog](CHANGELOG.md), [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
