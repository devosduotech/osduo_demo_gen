# OSDuo DemoGen

- Work on `feature/osduo-demogen-v1` for the v1 release candidate. Preserve GPL-3.0 and upstream attribution.
- Target Frappe/ERPNext v16. Use standard document APIs for generation; never synthesize ledger rows.
- Keep planning deterministic and independent of Frappe. Preserve legacy golden plans when adding pack features.
- Run developer mutation tests only on dedicated, egress-isolated test sites. This is a test policy, not an application prerequisite. Do not modify runtime core, publish releases, or upload snapshots.
- Run `python3 -m unittest discover -s osduo_demo_gen/tests` and follow `docs/ACCEPTANCE_TESTS.md` for runtime sign-off.
