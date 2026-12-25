# Test results

For the unreleased core Kamra PMS extension, the standalone suite passed
58 tests (11 skipped), including the legacy golden plans and deterministic
Kamra planning. The India `hotel` preview on a site without Kamra kept its
406-step ERPNext-only plan.

On the isolated `rc2-projects.localhost` Bench with Kamra 2.8.13 and `payments`,
the small India `hotel` run `DD-RUN-00078` (seed 17, end date 2026-12-25)
completed all 475 plan steps. It generated 12 rooms, 4 room types, 3 rate plans,
18 reservations, 12 settled invoices, 3 open folios and 43 registered folio
ledger entries. Install verification passed 23/23 and cleanup verification
passed 2/2. No generated Kamra records remained in the checked DocTypes;
Email Queue stayed at zero.

Release checks for v16.1.0 are recorded separately against the tested Git commit. The deployment-policy correction, reviewed companion hook scoping (including `kamra` and `payments`) and install-time demo-site configuration were validated at `913d40c0705b68c54d527b289835dc7590805be6`: standalone **68 run, 57 passed, 11 skipped**; Bench **35/35** and **64/64** with site email muting disabled and the legacy egress flag absent, including focused tests that `hrms`, `crm`, `kamra` and `payments` hooks are scoped out only during a mutation while unknown companion hooks still block, and that install-time configuration authorizes the site and clears real Webhook, Notification and GST API blockers; CLI `demo-gen configure` and `after_install` checks; focused worker authorization and Webhook guard checks; an inline System Notification probe confirming no Email Queue row and no HTTP or SMTP calls; three-month Spice Manufacturing **30/30** verification and **2/2** cleanup checks with 438 steps; India `hotel` small **23/23** verification and **2/2** cleanup checks with 406 steps; six-month custom Furniture Store **22/22** verification and **2/2** cleanup checks with 339 steps. Smoke runs left the Email Queue count unchanged at zero and used the legacy egress flag absent or `0`. The RC1 and RC2 records below are historical and do not represent reruns on v16.1.0.

## RC2 development acceptance

The runs below used the isolated v16 Bench described later on this page, with an end date of `2026-11-08` and seeds 1 or 17. All 25 India packs went through small dataset generation, verification and removal. The matrix reflects successful runs across RC2 development iterations; some packs passed on earlier source before later shared checks were added. **These results do not constitute customer approval.**

| India pack, small | Verification | Removal / residual checks |
| --- | ---: | --- |
| Calibration Laboratory | 23/23 | Removed, 2/2 |
| Catering | 31/31 | Removed, 2/2 |
| Civil Construction | 23/23 | Removed, 2/2 |
| Cloud Kitchen | 32/32 | Removed, 2/2 |
| Electrical Distributor | 23/23 | Removed, 2/2 |
| Electronics Assembly | 29/29 | Removed, 2/2 |
| Engineering Manufacturing | 26/26 | Removed, 2/2 |
| Equipment Assembly | 26/26 | Removed, 2/2 |
| Equipment Sales & Service | 26/26 | Removed, 2/2 |
| Food Processing | 30/30 | Removed, 2/2; smoke comparison passed |
| Furniture Store | 24/24 | Removed, 2/2 |
| Hotel | 23/23 | Removed, 2/2 |
| Industrial Distributor | 22/22 | Removed, 2/2 |
| Industrial EPC | 23/23 | Removed, 2/2 |
| Interior Construction | 23/23 | Removed, 2/2 |
| IT Services | 27/27 | Removed, 2/2 |
| Metal Fabrication | 27/27 | Removed, 2/2 |
| MEP Contracting | 23/23 | Removed, 2/2 |
| Multi-outlet Retail | 24/24 | Removed, 2/2 |
| Plastic Moulding | 26/26 | Removed, 2/2 |
| Restaurant | 32/32 | Removed, 2/2 |
| Solar EPC | 23/23 | Removed, 2/2 |
| Spice Manufacturing | 29/29 | Removed, 2/2 |
| Supermarket | 24/24 | Removed, 2/2 |
| Water Treatment EPC | 23/23 | Removed, 2/2 |

| Dataset | Runtime evidence |
| --- | --- |
| Civil Construction, retained shell | Same shell and inputs generated a fresh run: 23/23. Removal was killed after the transaction-deletion phase; retry finished and passed 2/2 cleanup checks. |
| US, UAE and Germany Furniture Store, small | 25/25, 25/25 and 26/26 respectively; backed-up removal on a site without India Compliance. |
| US Furniture Store, medium | 1,199 planned steps. Concurrent CLI removal was refused. After SIGKILL, same-input resume reused 199 steps and wrote the remaining 1,000. Verification passed 24/24, dedicated-site disposal passed ledger checks, and post-disposal verification passed 2/2. |
| India Electrical Distributor, medium | 1,480 planned and written, no failed or skipped steps; 22/22 verification and 2/2 cleanup checks. |
| India Food Processing, medium | 1,797 planned and written, no failed or skipped steps; 30/30 verification and 2/2 cleanup checks, including three batch sales traced to production. The first smoke comparison found a retained implicit Cash mapping. After ownership capture was added, the full medium rerun passed: all watched counts matched outside expected company bootstrap retention. |
| MariaDB connection loss | A second session could not acquire the live lock. After deliberately closing the owner's session, its next query failed; the second session acquired the released lock. |
| Desk queue and disposable-site guard | Duplicate Desk queue submission refused. A real RQ worker installed and removed US Furniture Store; verification passed 24/24 and 2/2. The disposal guard refused a temporary manual GL voucher; the test rolled the voucher back. |
| External references and shared settings | A manual invoice comment blocked cleanup before any removal. After the comment was removed, the manual journal draft survived DemoGen cleanup, the default company and shared payment account rows matched their baseline, and residual verification passed. |

The standalone RC2 run reported **67 tests, 57 passed, 10 skipped** and retained the 12 exact legacy golden-plan matches. The v16 Bench test runner passed **20/20** and **64/64** in its two categories on both the isolated India and non-India sites. Standalone planning generated all **56** medium and large pack/locale combinations; the largest plan was Catering large (26,761 steps). Ruff, Python compilation, JavaScript syntax and whitespace checks passed. The local build produced a `1.0.0rc2` wheel and sdist, with the upstream `NOTICE` in the sdist.

Development retries caught a v16 batch-ledger lookup mismatch and empty quality acceptance limits. The implementation now queries native batch availability and loads the inspection template's numeric limits before supplying measurements. A historical pilot with unregistered native POS consolidation records remains blocked by registry-only cleanup.

## RC1 baseline

## Standalone

- `python3 -m unittest discover -s osduo_demo_gen/tests`: **65 reported, 55 passed, 10 skipped** under Python 3.14.4, with Frappe and India Compliance absent. Skips cover runtime or India Compliance checks.
- Original golden plans: **12/12** exact matches after rebranding and planner extension.
- All 25 India packs produced deterministic small plans with unique keys and before-use dependencies. **56/56** medium and large plans built for all 28 pack/localization combinations at seed 5; the largest was Catering large (26,823 steps).
- Ruff, Python compilation, JavaScript syntax and Git whitespace checks passed. `uv build` produced the sdist and wheel for `1.0.0rc1`; inspection confirmed the industry YAML and Desk assets were in the wheel.

## Isolated v16 runtime

Frappe **16.68.0**, ERPNext **16.64.0**, India Compliance **16.12.0**, Python **3.14.10**, MariaDB **11.8.6**. Fresh CLI sites used a disposable Redis 8 socket and MariaDB socket. A Linux seccomp filter denied non-Unix sockets to the Bench processes and their descendants; real payment/GST credentials were not present. The Bench runner reported **20/20** and **61/61** in its two categories on the India site. The final rerun on the non-India site passed **20/20** and **62/62**; this included the independent-connection lock test and inline Desk install/removal.

| Run | Observed result |
| --- | --- |
| India Furniture Store, small | 292 planned; 328 resolved in the recorded run; no failures or skips; **22/22** verification checks. Backed-up removal completed and retained the company shell. |
| India Electrical Distributor, medium | 1,519 planned. A second CLI removal was rejected while generation held the lock. SIGTERM left `Interrupted` with 324 registry-counted documents. A different seed was rejected; the original retry recognized 252 planned steps and wrote 1,267 with no failures or skips. **22/22** verification; removal completed and **2/2** cleanup checks found no voucher ledger residue. |
| India Civil Construction, small | 422 planned, all written; **22/22** verification; backed-up cleanup completed and passed **2/2** checks. |
| India Spice Manufacturing, small, partial recovery | First attempt hit a missing v16 batch setting and quality parameter, producing `Partial`. After correction, retry reused 402 steps and wrote the 10 missing steps. **24/24** applicable checks passed. Early cleanup exposed implicit stock records and a Lead contact; ownership tracking was extended before the final regression run. |
| India Spice Manufacturing, small, final regression | 412 planned and written; **24/24** verification including Work Orders, batches and inspections. Backed-up removal completed with **2/2** cleanup checks: 452 removed registry records checked and no voucher ledger residue. |
| India Multi-outlet Retail, small, real worker | Desk API queued generation and removal. Both ran in a real RQ long-queue worker. All 320 steps completed, **22/22** verification and **2/2** cleanup checks passed. No browser was used. |
| US Furniture Store, small | 297 planned; **24/24** checks; backed-up registry cleanup completed. |
| UAE Furniture Store, small on a USD-default site | Detected a currency issue in Material Request mapping during the first attempt. After correction, retry reused 172 steps and wrote 125. **24/24** checks; backed-up registry cleanup completed. |
| Germany Furniture Store, small on a USD-default site | 305 planned; **25/25** checks; backed-up registry cleanup completed. |

Outstanding release gates: full size/pack and registration matrix, HRMS/Frappe CRM companion combinations, browser interaction and recovery across real worker failures, complete shared-master/config comparison, abrupt interruption throughout removal, and a secure snapshot restoration implementation. The results above do not imply parity with the [historical baseline](BASELINE_VALIDATION.md) on registry counts or full company teardown.
