# Deploy OSDuo DemoGen v16.1.0 on a demo, trial, or test server

1. Use Frappe and ERPNext v16, Python 3.14, MariaDB, and Redis on an Internet-connected VPS, local development environment, or shared Bench. Install from tag `v16.1.0` once published, on a fresh site using [Installation](INSTALLATION.md). Use India Compliance v16 for India; use a separate site without India Compliance for US, UAE and Germany.
2. Complete the ERPNext setup wizard. Installation of `osduo_demo_gen` authorizes the site and clears known integration blockers (GST **Enable API**, enabled Webhooks, outbound/scheduled email Notifications, and similar settings); review the site's integration settings against [Security](SECURITY.md) and leave live credentials unconfigured on the demo site. Network restrictions are optional.
3. Apply the settings needed by the selected pack:

   | Scenario | ERPNext setting |
   | --- | --- |
   | Manufacturing with operations | Enable **Operations and Job Cards** in Manufacturing Settings. |
   | Serial and batch scenarios | Enable **Activate Serial / Batch No for Item** in Stock Settings. |
   | Quality after a posted receipt or invoice | Enable **Allow to Make Quality Inspection After Purchase or Delivery** in Stock Settings. |
   | Native retail POS | Set **Invoice Type** to **POS Invoice** in POS Settings. |
   | Native subcontracting | Disable **Auto Create Subcontracting Order** in Buying Settings so DemoGen can own and register the order it creates. |

4. Build the Desk assets and restart web processes and long-queue workers after deployment. Confirm the site is configured (`osduo_demo_gen_enabled = 1`); re-apply the demo defaults after installing HRMS/CRM or migrating with:

   ```sh
   bench --site demo.localhost demo-gen configure
   ```

5. Preview, generate and verify a **three-month** dataset before trying longer periods:

   ```sh
   bench --site demo.localhost demo-gen preview --country IN --pack furniture_store --size small --seed 17 --end-date 2026-11-08
   bench --site demo.localhost demo-gen install --country IN --pack furniture_store --size small --seed 17 --end-date 2026-11-08
   bench --site demo.localhost demo-gen verify
   bench --site demo.localhost demo-gen uninstall --preview
   bench --site demo.localhost demo-gen uninstall --yes
   ```

   For **six months**, replace `--size small` in both commands with `--size custom --dataset '{"months":6}'`. This starts from the pack's small volume defaults. Verify and remove the first run before installing the next.

Cleanup requires a backup and removes registry-owned records only. Quiesce the site while comparing shared settings and ledgers. For eligible company-shell reuse or dedicated-site disposal see the [User Guide](USER_GUIDE.md) and [Security](SECURITY.md). To retire a kept site, complete registry cleanup, disable site authorization, then run `bench --site demo.localhost uninstall-app osduo_demo_gen`. Review retained shells and backups separately.
