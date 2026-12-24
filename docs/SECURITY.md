# Security and site isolation

Run this application on a fresh, dedicated demo or test site, without live credentials, payment gateway accounts, enabled webhooks or custom notifications. Production databases are unsupported. Authorization is off by default. GST API access must be disabled. Reviewed apps are enforced by an allowlist. Standard ERPNext email-only notifications are permitted on the isolated site; generation mutes Frappe email in its execution context and restores temporary flags.

## Required network controls

Before authorizing the site, apply default-deny outbound policy to the **web process, workers, scheduler, CLI and subprocesses**. Permit only required internal database and Redis traffic; permit no SMTP, SMS, WhatsApp, payment, government API, webhook or general Internet endpoint. Block IPv4 and IPv6. Use dedicated infrastructure or isolated Unix sockets, not a mixed tenant process. Validate the policy from each runtime process. Do not configure usable third-party credentials.

The attestation flag records the operator’s decision; the application cannot inspect infrastructure firewalls. Application-level checks and email flags do not attest external isolation and do not replace this policy.

```sh
bench --site demo.localhost set-config -p osduo_demo_gen_egress_isolated 1
bench --site demo.localhost set-config -p osduo_demo_gen_enabled 1
# Disable new mutations:
bench --site demo.localhost set-config -p osduo_demo_gen_enabled 0
bench --site demo.localhost set-config -p osduo_demo_gen_egress_isolated 0
```

Restart long-lived processes after site configuration changes. Disablement is not cancellation of work already holding the lock; monitor status and allow a graceful stop. `--force` only confirms ordinary preflight warnings. SIGKILL and host failure cannot be intercepted; MariaDB releases the advisory lock on session loss, and the next owner identifies abandoned runs.

The lock serializes DemoGen operations on one MariaDB primary. It does not block general ERPNext users, database maintenance, replication failover, or third-party app writes. Keep the site quiescent for cleanup. Registry-owned vouchers are removed with their associated ledger rows, and stock affected by removal is settled. External references and shared stock pairs block cleanup. Unregistered company shell/accounts are retained because ERPNext Company deletion can cascade into manually created data. Database backups live under site-private backup storage and must be handled as sensitive files.

Mutation SQL and the advisory lock use the same MariaDB session, with driver auto-reconnect disabled while held. Desk enqueue requests additionally serialize their queue status updates in Redis. A queued job still needs to acquire the MariaDB lock when it starts; a CLI mutation may get there first. References are checked at preview and again during deletion. ERPNext users and other apps can write independently of this advisory lock, so the check is not a substitute for stopping other writers during cleanup.

Snapshot creation, raw SQL restoration and auto-publishing are disabled. Treat old upstream artifacts as untrusted SQL and do not restore them using this app. New-site credentials belong in interactive prompts or the operator’s secrets system.

Private snapshots remain disabled pending an authenticated manifest and restore validation, a destination authorization check independent of the incoming database, and a tested backup and recovery procedure. The retained-site command does not consume snapshot files.

## Dedicated-site disposal

Only on a dedicated, egress-isolated test site, explicitly designate it and repeat its exact name:

```sh
bench --site demo.localhost set-config -p osduo_demo_gen_disposable_site 1
bench --site demo.localhost demo-gen dispose-site --yes --confirm-site demo.localhost
```

The command holds the normal site lock, checks for unowned ledger vouchers in demo companies, invokes backed-up registry-only cleanup and verifies that the demo companies have no remaining GL, stock or payment ledger entries. Manual references can still block cleanup. Company shells and unrelated site records are retained. If an empty environment is required, provision a fresh isolated site using the normal Bench procedure.
