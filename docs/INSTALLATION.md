# Install OSDuo DemoGen v16.1.0

Requirements: Frappe Framework v16, ERPNext v16, Python 3.14, MariaDB, Redis. Install matching India Compliance v16 for India; install the other localizations on separate sites without India Compliance. HRMS, Frappe CRM and Kamra PMS (with `payments`) are optional reviewed companions, not generation requirements.

On an Internet-connected or offline Bench, shared or dedicated, get the apps and create a separate demo or test site:

```sh
bench get-app erpnext --branch version-16
bench get-app india_compliance https://github.com/resilient-tech/india-compliance --branch version-16
bench get-app --branch v16.1.0 https://github.com/devosduotech/osduo_demo_gen.git
bench new-site demo.localhost --install-app erpnext --install-app india_compliance --install-app osduo_demo_gen
bench build --app osduo_demo_gen
```

For a US, UAE or Germany site, omit `--install-app india_compliance`. Use the interactive password prompts or your approved secret workflow. Complete ERPNext’s setup wizard in the chosen locale. Start the Bench and its long-queue worker. Installation authorizes the demo site (`osduo_demo_gen_enabled = 1`) and clears the known integration blockers, including GST **Enable API** on India sites and enabled email notifications from HRMS/CRM. Restart Bench processes afterwards so long-lived workers see the site configuration. To opt out, set `osduo_demo_gen_auto_configure = 0` before installing; to re-apply the defaults after installing HRMS/CRM or running `bench migrate`, use `bench --site demo.localhost demo-gen configure`. Review the remaining integration checks in [Security](SECURITY.md).

Installing alongside or over `erpnext_demo_gen` on an existing site is unsupported. The installer refuses the upstream app or an existing `Demo Data Run`/`Demo Data Record` schema. Clear and verify upstream data using its own tools on the original site; install the derivative on a fresh site. There is no automatic rename or registry migration.

For core Kamra PMS demo data on an existing v16 demo site, install Kamra and
`payments`, migrate the site after updating DemoGen, and restart the Bench
workers so they load the registry hooks. See [Kamra PMS demo data](KAMRA_PMS.md).
