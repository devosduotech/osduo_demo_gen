# Architecture

| Layer | Location | Responsibility |
| --- | --- | --- |
| Catalogues | `osduo_demo_gen/packs/`, `industry_catalog.py` | YAML pack inheritance, curated industry profiles and schema validation |
| Configuration | `config/__init__.py`, `locales/` | Validate options, limit volumes, resolve modules, select tax and currency behavior |
| Planning | `planner/masters.py`, `planner/transactions.py`, `planner/industries.py` | Seeded RNG streams, plan keys and before-use dependencies; no database writes |
| Execution | `setup/company.py`, `writers/`, `registry/` | Company setup; standard Frappe insert/submit and ERPNext mappings; transaction and ownership checkpoints |
| Coordination | `coordinator.py`, `jobs.py`, `service.py` | Authorization, advisory lock, interrupt/stale recovery, worker progress and status transitions |
| Entry points | `commands.py`, `api.py`, `osduo_demo_data/page/demo_gen/` | CLI and System Manager Desk UI over the service layer |
| Verification/cleanup | `verify/`, `uninstall/` | ERPNext reports, ledger checks, plan integrity, backed-up registry deletion |

Mutation entry points share the default-off authorization flag and integration checks in `coordinator.py`. Desk checks before queueing, and workers recheck before writing. Notification-log work generated in a mutation runs inline under the same email suppression flags so it cannot send email later from a separate worker. Document hooks, DocType class overrides/extensions and job hooks of the reviewed companions `hrms`, `crm`, `kamra` and `payments` are scoped out for the executing context during a mutation and restored afterwards; unreviewed companion hooks still block. Queue and hook overrides are scoped to the executing context; they do not change other sites' settings. The legacy egress flag does not participate in authorization.

The India hotel pack records whether Kamra was enabled in the run parameters,
so verification and resume reconstruct the same plan. Kamra's controllers
open guest folios and the standard posting APIs settle them. Registry hooks
record the folios, ledger entries and other generated side effects in the
same transaction as their generating step.
| Snapshot compatibility | `snapshot.py` | Read-only version/identity helpers; disposable test-site setup helper; no snapshot mutation |

The writer commits a step and its registry row together. Resume indexes live resolved keys; unresolved required steps become a failed or partial outcome. Setup components that require several ERPNext operations use the same registry where possible. Implicit core side effects need their own ownership and acceptance checks.

ERPNext can commit POS consolidation inside the closing-entry submission. DemoGen registers the draft closing entry first and records the merge logs and consolidated Sales Invoices in a before-commit callback. On resume, a submitted closing is reused, or a failed closing is retried through ERPNext. Cleanup uses those registry entries to account for generated stock and GL vouchers.

MariaDB owns the mutation lock for the same session used to write the dataset. `COMMIT` does not release it; loss of the connection does. After acquiring the lock, the next mutation marks old `Running`/`Uninstalling` rows recoverable. Redis worker status is supplemental. See [Security](SECURITY.md) for the limits of the lock and integration boundary.

Industry-specific data is declarative. Shared generators emit ERPNext documents via `writers/industry.py` and `writers/pos.py`; localization and trading still use the inherited writers. The optional-app report inspects installed app, DocType and field presence. An optional generator must declare its dependencies, avoid external calls, preserve registry checkpoints, and pass runtime cleanup and reconciliation tests before enablement.
