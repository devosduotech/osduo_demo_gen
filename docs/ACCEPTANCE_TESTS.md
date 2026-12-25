# Acceptance tests

Standalone:

```sh
python3 -m unittest discover -s osduo_demo_gen/tests
python3 -m compileall -q osduo_demo_gen
node --check osduo_demo_gen/osduo_demo_data/page/demo_gen/demo_gen.js
uv build
```

Runtime: use the dedicated, egress-isolated developer test Bench for defence in depth. Omit `osduo_demo_gen_egress_isolated` on one authorized test site and use `0` on another; no application check should depend on either setting. Complete setup and disable the GST API in GST Settings before authorizing the site. To run the existing tests:

```sh
bench --site demo.localhost set-config -p allow_tests True
bench --site demo.localhost run-tests --app osduo_demo_gen
```

Before running a scenario, enable the v16 features it requires: **Operations and Job Cards** in Manufacturing Settings; **Activate Serial / Batch No for Item** and **Allow to Make Quality Inspection After Purchase or Delivery** in Stock Settings; and **POS Invoice** as the invoice type in POS Settings. The quality setting supports inspections referencing the posted purchase receipt or sales invoice. For the native subcontracting scenario, disable **Auto Create Subcontracting Order** in Buying Settings so DemoGen can register the order it creates. Run the US, UAE and Germany packs on a site without India Compliance.

Take a pre-run baseline of company/default company, watched transactions/ledgers, payment account child rows, tax settings and shared masters. Execute for both legacy India packs, the three Furniture Store locale variants on their corresponding sites, and all new India packs:

```sh
bench --site demo.localhost demo-gen preview --country IN --pack spice_manufacturing --size small --seed 17 --end-date 2026-11-08
bench --site demo.localhost demo-gen install --country IN --pack spice_manufacturing --size small --seed 17 --end-date 2026-11-08
bench --site demo.localhost demo-gen verify
bench --site demo.localhost demo-gen uninstall --preview
bench --site demo.localhost demo-gen uninstall --yes
```

For removal, run `demo-gen verify --run DD-RUN-...` after uninstall to check for residual owned records and voucher ledger rows. Compare non-demo values rather than expecting the app to delete the company shell. `tests.smoke.run` compares watched counts outside expected retention; `strict_site_restore: True` reports even those retained differences.

For the Kamra extension, run the small India `hotel` pack on an isolated site
with `kamra`, `payments` and `pause_scheduler: 1`. Check for 12 rooms, 4 room
types, 3 rate plans, 18 reservations, 12 settled folios and 3 open folios.
Confirm the generated folio ledger entries appear in the ownership registry,
then uninstall and compare the PMS and Email Queue counts to the baseline.

Use medium Electrical Distributor for trading and recovery, plus a medium industry or localized pack for representative volume coverage. Record the exact inputs, planned and completed counts, verification results, cleanup results and any failures. Use a separate isolated site for simultaneous tests.

| Test | Expected result |
| --- | --- |
| Site authorization and integrations | Disabled site refuses CLI, Desk and worker mutations including force. Authorized sites can generate and remove data with the legacy flag unset, `0` or `1`. External integration risks block with actionable errors, and harmless internal notification configurations are allowed. Scoped email suppression also covers deferred Notification Log creation. |
| Concurrency and graceful interruption | Launch Electrical Distributor medium; wait for committed steps. A second CLI or Desk removal cannot acquire the site lock. Send SIGINT/SIGTERM and check Interrupted and preserved committed keys. Repeat after killing the process to verify abandonment detection; do not expect graceful handling on SIGKILL. |
| Resume and determinism | Retry the same end date, seed and options; verify completed keys are reused. Attempt a different seed, duplicate install, removal retry as install, and unrelated existing company. Compare GL, aging and stock aggregates across same-input fresh runs. |
| Partial execution | Induce a rejected write in the test harness; assert failed/skipped steps, partial/failed job state and a nonzero CLI outcome. Remove the condition and retry. |
| Safe removal | Add a manual transaction to the demo company, an external reference to a generated voucher, and a manually attached contact. Confirm preview/refusal/retention as applicable, delete the test blockers manually, retry, then verify original records and settings. |
| Desk | System Manager and unauthorized role; actual long worker, preview options, job/run progress, controlled resume, confirmation/backups, browser polling and verification. Confirm CLI runs appear in Desk while locked. |
| Industry integrity | Reconcile BOM/Work Order/stock quantities, batches/expiry and quality links, outlet stock transfers, project material issues and linked billing. Unsupported workflows must remain outside the reported pass count. |

`tests/test_execution.py` exercises coordinator exclusion using an independent MariaDB session. `tests/test_page_jobs.py` invokes job entry points inline; it does not replace a browser with live workers.
