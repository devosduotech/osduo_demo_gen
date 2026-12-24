# Software requirements

## Purpose and actors

OSDuo Tech LLP needs repeatable fictional datasets for ERPNext demos, implementation evaluation, training and testing. System Managers configure, preview, run, verify and remove data. Site operators authorize the demo or test site and review integrations. Internet-connected sites are supported; production databases are not intended for this workflow.

## Functional requirements

1. Install as `osduo_demo_gen` on Frappe/ERPNext v16. Preserve upstream history, copyright, GPL-3.0, legacy India/US/UAE/Germany packs and matching-input recovery.
2. Validate configuration before writing: country/currency localization, industry, pack revision, company, end date, seed, volumes, modules and scenarios. Estimate plan counts and resolve scenario dependencies.
3. Produce end-to-end CRM, buying, selling, financial and inventory workflows. Industry packs add manufacturing/quality, hospitality, retail, projects/EPC, equipment/service and IT/calibration examples using supported ERPNext document types. Optional apps must be capability checked; specialized workflows without a supported adapter are not standard coverage.
4. Maintain an ownership registry across commits, provide accurate progress and failure states, and resume interrupted or partial work without duplicating committed keys.
5. Protect real and shared business data: exclusive mutation lock, default-off authorization, integration-risk checks and scoped email suppression, backup, deletion preview, explicit confirmation, safe retries and retained-record reporting. Network isolation is optional.
6. Verify ledgers, tax, stock, registry, dependencies and available industry workflows. Required failures must produce a failed verification result. Snapshot capture and restore require a separate safety and acceptance design.
7. Provide Desk and CLI interfaces, automated tests and a release-readiness decision backed by recorded results.

The [traceability matrix](IMPLEMENTATION_STATUS.md) records actual coverage and gaps against the full consolidated development assignment.
