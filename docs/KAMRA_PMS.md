# Kamra PMS demo data

On a demo site with Kamra PMS and its required `payments` app installed, the
India `hotel` pack automatically adds a Kamra property alongside the ERPNext
hospitality dataset. Use the same pack in Desk or on the CLI:

```sh
bench --site demo.localhost demo-gen preview --country IN --pack hotel --size small
bench --site demo.localhost demo-gen install --country IN --pack hotel --size small
bench --site demo.localhost demo-gen verify
```

In Kamra (`/kamra`), select **OSDuo Demo Palm Hotel**. The small dataset includes
4 floors, 4 room types, 12 rooms, 3 rate plans, 12 fictional guests, 18
reservations and 15 guest folios. It includes checked-out stays with settled
invoices, checked-in stays with open balances, and confirmed bookings. Kamra
prices the stays and posts the charges, payments and folio ledger entries.

The dates are relative to the pack's end date, which also becomes the property's
business date. Use today's end date to see the demo's arrivals and stays around
the current date. Keep the scheduler paused on the demo site (`pause_scheduler:
1`) so the staged stays and business date do not advance automatically.

The DemoGen run owns the property and its generated records. Use the regular
DemoGen uninstall preview and backed-up removal to clean up the dataset. Manual
records linked to generated Kamra records may block removal. See
[Security](SECURITY.md) for site authorization and integration behavior.
