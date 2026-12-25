# User guide

Use a demonstration, trial, or test site. Installation authorizes the site and clears the known integration blockers; the Desk page shows the authorization status and any remaining integration settings that block generation. An operator can toggle authorization with `bench --site SITE set-config -p osduo_demo_gen_enabled 1` (or `0`), and re-apply the demo defaults with `bench --site SITE demo-gen configure`. Preview and verification remain available as read-only operations. See [Security](SECURITY.md).

Open **OSDuo DemoGen** in Desk as a System Manager, select country, industry/pack and size, and preview the plan. Currency follows the locale. The preview reports planned steps by DocType, resolved modules/scenarios and operational warehouses. Company setup and implicit ERPNext records are additional.

On sites with Kamra installed, the India `hotel` pack also generates [Kamra PMS demo data](KAMRA_PMS.md).

| Size | Months | Volumes |
| --- | ---: | --- |
| Small | 3 | Pack small defaults |
| Medium | 12 | Pack medium defaults |
| Large | 24 | Pack large defaults; may take hours |
| Custom | 1–24 | Starts from the pack’s small defaults; change selected volumes |

Custom keys: `months` (1–24), `customers` (2–200), `suppliers` (1–60), `items` (1–300), `warehouses` (1–12), `projects` (1–20 where applicable), `sales_invoices` (20–4,000) and `purchase_invoices` (minimum trade bills, 1–1,000). Volumes configure the planner; replenishment, returns and implicit setup can add documents. There is at least one item per catalogue family and at least one customer per sales channel where possible. Warehouse count controls the pack's operational warehouses, excluding ERPNext defaults and office supplies. The total plan is capped at 35,000 steps. Batch scenarios also require **Activate Serial / Batch No for Item** in Stock Settings; preview reports this prerequisite.

Example:

```sh
bench --site demo.localhost demo-gen preview --country IN --pack spice_manufacturing \
  --size custom --seed 17 --end-date 2026-11-08 \
  --dataset '{"months":6,"items":30,"sales_invoices":80,"scenarios":["quality"]}'
```

Use the same options with `demo-gen install`. Selling, buying, accounting and stock run together. Optional modules and scenario keys depend on the pack and appear in preview. Quality and subcontracting require manufacturing; native POS requires the related retail scenario. Serialized transfers require two operational warehouses. Project count drives project masters, procurement, timesheets and any selected milestone billing. Employee counts, independent currency overrides and arbitrary tax rates are unavailable.

`demo-gen status`, `history` and `verify` inspect the run. `Partial` means one or more required steps did not complete. `Interrupted` or an abandoned `Running` state can be retried with the same seed, end date, pack, options and company. A removal failure requires a removal retry, not a generation retry.

Use `demo-gen uninstall --preview` and inspect ownership and conflicts before confirming `demo-gen uninstall`. In Desk, type the target company or run to confirm. Removal always makes a database backup. The company shell and implicit setup remain, and the previous default company is restored if the demo company is still selected. To reuse an eligible shell, pass its exact name with `--demo-company-name` and `--dataset '{"reuse_company":true}'`. Reuse requires matching localization and pack, an unchanged cleanup baseline, and no ledger activity in the retained company. Otherwise, use a new company name.
