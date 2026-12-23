# Upstream baseline validation

These results were supplied for commit `01d5b4f56dfeeb6b477e8b3ee95c2b7fabbee5ab`; they are not results for the derivative.

| Environment | Version |
| --- | --- |
| Frappe / ERPNext | 16.68.0 / 16.64.0 |
| HRMS / India Compliance / Frappe CRM | 16.61.0 / 16.12.0 / 1.92.0 |
| Python / Node / MariaDB / Bench | 3.14.10 / 24.24.0 / 11.8.6 / 5.31.1 |

- Furniture Store small: 290 planned, 303 registered, no failures or skips; 19/19 checks. Same-seed regeneration gave identical financial and inventory aggregates.
- Electrical Distributor medium: 1,531 planned and 1,545 registered; interrupted after 218 registry entries. The fix recognized 203 completed plan steps and wrote the remaining 1,328. Verification passed 19/19, while duplicates and changed inputs were rejected.
- The upstream removal removed all 1,545 registered records, restored the original/default company and left zero rows in nine checked transaction DocTypes.

Snapshot restoration, concurrent execution, Desk recovery and full shared-master comparison were not validated at the baseline. The derivative retains the deterministic fixtures but changes removal policy and registry coverage, so exact registry totals and teardown results must be evaluated separately.
