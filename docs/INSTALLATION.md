# Install OSDuo DemoGen v16.1.0

Requirements: Frappe Framework v16, ERPNext v16, Python 3.14, MariaDB, Redis. Install matching India Compliance v16 for India; install the other localizations on separate sites without India Compliance. HRMS and Frappe CRM are optional installed companions, not generation requirements.

On a dedicated Bench, get the apps and create a new site:

```sh
bench get-app erpnext --branch version-16
bench get-app india_compliance https://github.com/resilient-tech/india-compliance --branch version-16
bench get-app --branch v16.1.0 https://github.com/devosduotech/osduo_demo_gen.git
bench new-site demo.localhost --install-app erpnext --install-app india_compliance --install-app osduo_demo_gen
bench build --app osduo_demo_gen
```

For a US, UAE or Germany site, omit `--install-app india_compliance`. Use the interactive password prompts or your approved secret workflow. Complete ERPNext’s setup wizard in the chosen locale. Start the Bench and its long-queue worker. Before enabling data generation, apply and test controls in [Security](SECURITY.md). For an India site, turn off **Enable API** in GST Settings, including on a new site if that setting defaults on.

Installing alongside or over `erpnext_demo_gen` on an existing site is unsupported. The installer refuses the upstream app or an existing `Demo Data Run`/`Demo Data Record` schema. Clear and verify upstream data using its own tools on its original isolated site; install the derivative on a fresh site. There is no automatic rename or registry migration.
