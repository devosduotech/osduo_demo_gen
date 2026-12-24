# Release notes — v1.0.0-rc.2 development

This candidate extends the existing 25 India packs with native ERPNext manufacturing, stock, POS, procurement, project and asset workflows. It adds eligible retained-company reuse and a CLI disposal preflight for dedicated sites. See [test results](TEST_RESULTS.md) for runtime evidence and open gates. This candidate is for internal evaluation.

Curated industry packs use revision 2. Remove existing revision-1 demo runs through registry-only cleanup before installing the revised packs. The inherited Furniture Store and Electrical Distributor planners retain their original profiles.

Install on a fresh, dedicated site. No upstream database migration or co-installation is supported. Snapshot mutations and release publishing are disabled; the former bulk removal and backup bypass options were removed. Verify the runtime matrix and known limitations in [Implementation Status](IMPLEMENTATION_STATUS.md) before considering rollout.
