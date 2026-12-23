# Security and site isolation

Run this application on a dedicated demo site, without live credentials, payment gateway accounts, enabled webhooks or custom notifications. GST API access must be disabled. Reviewed apps are enforced by an allowlist. Standard ERPNext email-only notifications are permitted on the isolated site; generation mutes Frappe email in its execution context and restores temporary flags.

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

Snapshot creation, raw SQL restoration and auto-publishing are disabled. Treat old upstream artifacts as untrusted SQL and do not restore them using this app. New-site credentials belong in interactive prompts or the operator’s secrets system.
