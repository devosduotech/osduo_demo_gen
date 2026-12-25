# Deployment safety and integration checks

Run DemoGen on a separate demonstration, customer trial, or test site. Internet-connected VPSs, local development and shared multi-site Benches are supported. Do not generate fictional accounting or stock data in a live production database. Site authorization is off by default.

## Authorization

```sh
# Disable new mutations:
bench --site SITE set-config -p osduo_demo_gen_enabled 0
# Re-enable:
bench --site SITE set-config -p osduo_demo_gen_enabled 1
```

Installation on a dedicated demo, trial or test site sets `osduo_demo_gen_enabled = 1` and clears the known integration blockers listed below by default. Set `osduo_demo_gen_auto_configure = 0` in site configuration before installing to opt out and keep authorization manual. The install hook never fails installation on an unfixable integration; it logs the remaining blocker instead. Run `bench --site SITE demo-gen configure` to apply the same defaults again after installing HRMS/CRM, `bench migrate`, or restoring standard notifications. Restart long-lived processes after site configuration changes so workers see the new value. Disabling authorization does not cancel work already holding the lock. CLI and Desk mutations, including retries and removal, use the same authorization and integration checks. Desk checks before queueing and the worker checks again before writing. `--force` cannot override these checks. Preview and verification need no mutation authorization.

The legacy `osduo_demo_gen_egress_isolated` key is ignored, whether absent, `0`, or `1`. Outbound firewall controls are optional defence in depth, especially for a demo site sharing infrastructure or running independently developed integrations. No firewall change or dedicated VM is required.

## Integration safeguards

- DemoGen mutes Frappe email and suppresses the Frappe v16 mail queue builder in its execution context. Its in-app Notification Log jobs run inline so a separate worker cannot create follow-up emails outside that context. The flags and queue guard are restored when execution ends.
- Install-time setup disables enabled Webhooks, GST **Enable API**, Google Calendar and Contacts push, email alerts on active Workflows, enabled DocType Event Flow Triggers, active document/permission-query Server Scripts (when server scripting is on), and enabled outbound or scheduled-email Notification rules (including HRMS standard email notifications such as *Exit Interview Scheduled*). It removes Payment Gateway Accounts. All changes are site-local and reversible; `check_integrations()` continues to enforce every one of these checks before each mutation.
- Standard ERPNext email rules for document events are covered by email suppression. Harmless System Notification rules are permitted. A scheduled System Notification can generate email outside the active run; it blocks when an outgoing account is enabled. Other enabled outbound or unsupported notification channels (such as SMS or WhatsApp) are disabled by install-time setup or block rather than being switched off during a run.
- An installed companion app is not in itself a blocker. For the reviewed companions `hrms` (Frappe HR), `crm` (Frappe CRM), `kamra` (Kamra PMS) and its required `payments` app, DemoGen scopes out their document-event hooks, DocType class overrides/extensions, and job hooks only while a demo mutation executes. Their scheduled jobs, normal Desk behavior, permission/request hooks and other hooks are unchanged once the run finishes. HRMS, Frappe CRM and Kamra PMS demo data generation is not implemented in this release; the India `hotel` pack generates ERPNext hospitality-themed accounting and trading records, while rooms, reservations and folios must be created manually in Kamra outside DemoGen runs. Kamra's scheduled channel-manager, ARI, webhook, outreach and telemetry jobs and its request-context hooks are not controlled by DemoGen, so keep `pause_scheduler` or normal site settings in place if outbound traffic must be avoided. Unreviewed apps that register those hooks still block mutations because DemoGen cannot reliably isolate their effects. The Desk page reports the detected configuration or capability.

Use demonstration credentials only. These checks do not sandbox arbitrary third-party Python, schedulers, scripts or integration services. During a DemoGen mutation, other work in the same worker process also sees the scoped companion hooks; avoid concurrent manual HRMS/CRM/Kamra work during generation or cleanup. Review customizations on the demo site, avoid changing integration settings while a run is active, and consider network controls if custom code can handle demo records. DemoGen does not globally disable unrelated integrations or stop workers that were independently scheduled. On shared Benches, apply any necessary changes to the demo **site**, not to another site's integration configuration.

The lock serializes DemoGen operations on one MariaDB primary. It does not block general ERPNext users, database maintenance, replication failover, or third-party app writes. Keep the site quiescent for cleanup. Registry-owned vouchers are removed with their associated ledger rows, and stock affected by removal is settled. External references and shared stock pairs block cleanup. Unregistered company shell/accounts are retained because ERPNext Company deletion can cascade into manually created data. Database backups live under site-private backup storage and must be handled as sensitive files.

Mutation SQL and the advisory lock use the same MariaDB session, with driver auto-reconnect disabled while held. Desk enqueue requests additionally serialize their queue status updates in Redis. A queued job still needs to acquire the MariaDB lock when it starts; a CLI mutation may get there first. References are checked at preview and again during deletion. ERPNext users and other apps can write independently of this advisory lock, so the check is not a substitute for stopping other writers during cleanup.

Snapshot creation, raw SQL restoration and auto-publishing are disabled. Treat old upstream artifacts as untrusted SQL and do not restore them using this app. New-site credentials belong in interactive prompts or the operator’s secrets system.

Private snapshots remain disabled pending an authenticated manifest and restore validation, a destination authorization check independent of the incoming database, and a tested backup and recovery procedure. The retained-site command does not consume snapshot files.

## Dedicated-site disposal

Only on a disposable demo or test site, explicitly designate it and repeat its exact name:

```sh
bench --site demo.localhost set-config -p osduo_demo_gen_disposable_site 1
bench --site demo.localhost demo-gen dispose-site --yes --confirm-site demo.localhost
```

The command holds the normal site lock, checks for unowned ledger vouchers in demo companies, invokes backed-up registry-only cleanup and verifies that the demo companies have no remaining GL, stock or payment ledger entries. Manual references can still block cleanup. Company shells and unrelated site records are retained. For an empty environment, provision a fresh site using the normal Bench procedure.
