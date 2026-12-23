# Test results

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
