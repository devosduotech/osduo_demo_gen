# OSDuo DemoGen

**Realistic Business Data. Ready for Demonstration.**

OSDuo DemoGen is a multi-industry demo data generator for ERPNext v16, providing realistic fictional business datasets for customer demonstrations, training, development and testing. **v16.1.0** is the initial public release version from **OSDuo Tech LLP**. The Frappe application name is `osduo_demo_gen`.

Use a **fresh, dedicated, outbound-isolated demo or test site**. Production ERPNext databases, migration from `erpnext_demo_gen`, and co-installation with that app are unsupported.

## Catalogue and workflows

The [industry catalogue](docs/INDUSTRY_PACKS.md) lists all **25 India packs** across manufacturing, retail, hospitality, distribution, construction, EPC and services. Furniture Store also supports **United States (USD), United Arab Emirates (AED), and Germany (EUR)** on sites without India Compliance.

Core trading includes native ERPNext CRM, selling, buying, accounting and stock. Depending on the pack, scenarios add RFQs, batch and serial tracking, multi-level manufacturing, quality inspections, native POS sessions and returns, project procurement and costing, or asset depreciation and maintenance. See [release notes](docs/RELEASE_NOTES.md) for scope.

| Dataset | Period | Guidance |
| --- | ---: | --- |
| `small` | 3 months | Recommended starting point. The RC2 runtime matrix covered all India packs and Furniture Store localizations. |
| `custom` with `{"months":6}` | 6 months | Keeps the pack's small volume defaults unless overridden. Preview before generation. |
| `medium` | 12 months | Representative runtime coverage. |
| `large` | 24 months | Planner coverage; full runtime acceptance remains incomplete. |

## Install and authorize

Prerequisites: **Frappe v16, ERPNext v16, Python 3.14, MariaDB, and Redis**. Install matching India Compliance v16 for India. Complete ERPNext setup on the fresh site. See [Installation](docs/INSTALLATION.md) for new-site commands.

```sh
bench get-app --branch v16.1.0 https://github.com/devosduotech/osduo_demo_gen.git
bench --site demo.localhost install-app osduo_demo_gen
bench build --app osduo_demo_gen
```

Authorization is off by default. First apply and test the outbound network policy in [Security](docs/SECURITY.md), disable **Enable API** in GST Settings on India sites, and remove usable external integration credentials and enabled outbound integrations. Then authorize the site:

```sh
bench --site demo.localhost set-config -p osduo_demo_gen_egress_isolated 1
bench --site demo.localhost set-config -p osduo_demo_gen_enabled 1
```

`osduo_demo_gen_egress_isolated` is an operator attestation, not a firewall control. See [Deployment](docs/DEPLOYMENT.md) for scenario-specific ERPNext settings.

## Generate, verify and remove

In Desk, sign in as a **System Manager** and open **OSDuo DemoGen** at `/desk/demo-gen`. Desk jobs require a long-queue worker. For CLI generation, choose one of these datasets after preview:

```sh
bench --site demo.localhost demo-gen list-packs
bench --site demo.localhost demo-gen preview --country IN --pack furniture_store --size small --seed 17 --end-date 2026-11-08
bench --site demo.localhost demo-gen install --country IN --pack furniture_store --size small --seed 17 --end-date 2026-11-08
```

For six months, use the following options with `preview` and then `install`:

```sh
bench --site demo.localhost demo-gen preview --country IN --pack furniture_store --size custom --seed 17 --end-date 2026-11-08 --dataset '{"months":6}'
```

Retry interrupted generation with the same inputs, including the explicit end date. To verify and remove the data:

```sh
bench --site demo.localhost demo-gen verify
bench --site demo.localhost demo-gen uninstall --preview
bench --site demo.localhost demo-gen uninstall --yes
```

Removal requires a successful database backup and deletes eligible registry-owned records. It retains the company shell and refuses external-reference conflicts. See the [User Guide](docs/USER_GUIDE.md) for eligible shell reuse, and [Security](docs/SECURITY.md#dedicated-site-disposal) for exact-name confirmation and disposal safeguards.

## Limitations

HRMS and Frappe CRM data generation, independent selection of core trading modules, hotel reservations and housekeeping, specialized calibration and advanced industry integrations are deferred. Snapshot creation and restoration remain disabled. Full browser, large dataset, exhaustive shared-master and distributed failover acceptance are incomplete. See [Implementation Status](docs/IMPLEMENTATION_STATUS.md) and [Test Results](docs/TEST_RESULTS.md).

## Documentation and contributions

- [Installation](docs/INSTALLATION.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](docs/SECURITY.md)
- [User Guide](docs/USER_GUIDE.md) · [Industry Packs](docs/INDUSTRY_PACKS.md) · [Release Notes](docs/RELEASE_NOTES.md) · [Changelog](CHANGELOG.md)
- [Acceptance Tests](docs/ACCEPTANCE_TESTS.md) · [Architecture](docs/ARCHITECTURE.md) · [Developer Guide](docs/DEVELOPER_GUIDE.md) · [Contributing](CONTRIBUTING.md)

OSDuo DemoGen is a GPL-3.0 derivative of [thava/erpnext_demo_gen](https://github.com/thava/erpnext_demo_gen) by Thava Alagu and contributors. See [NOTICE](NOTICE) and [license.txt](license.txt) for attribution and licence terms.
