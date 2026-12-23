# Deployment

Deploy the feature branch on a disposable Bench matching the required v16 versions. Use [Installation](INSTALLATION.md) on a fresh site, apply egress restrictions and authorize per [Security](SECURITY.md). Restart long-queue workers after deploying app updates.

Run preview, generation, verification, interruption/recovery and cleanup acceptance. Capture source revision, versions, inputs, DocType counts, check failures and cleanup differences. Quiesce the site before comparing shared config and ledgers. Disable DemoGen after testing when operators should no longer mutate the site.

For rollback of an experimental deployment, restore the pre-test backup to an isolated site or retire the disposable site. To remove the app from a retained dedicated site, first finish demo registry cleanup, disable site authorization, then run `bench --site demo.localhost uninstall-app osduo_demo_gen`. Company shells and retained data must be reviewed separately. No release or snapshot publication belongs to this deployment cycle.
