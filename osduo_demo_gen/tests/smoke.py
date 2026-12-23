"""End-to-end smoke test: install, verify, uninstall, and prove nothing else changed.

Not a unit test (it commits and takes minutes), so it is not named test_*.py. Run it
on a disposable site that already has some non-demo data, e.g.:

    bench --site demo-data.localhost execute osduo_demo_gen.tests.smoke.run \\
        --kwargs '{"country": "IN", "pack": "furniture_store", "seed": 11}'

    count rows of watched tables -> install -> verify -> uninstall -> verify cleanup
    -> compare counts, reporting the deliberate retention of company bootstrap data
"""

import frappe

# Shared and transactional tables, plus expected company-bootstrap retention.
WATCHED = (
	"Company",
	"Account",
	"Cost Center",
	"Warehouse",
	"Fiscal Year",
	"Customer",
	"Supplier",
	"Item",
	"Item Group",
	"Item Price",
	"Address",
	"Contact",
	"Dynamic Link",
	"Payment Terms Template",
	"Sales Taxes and Charges Template",
	"Sales Taxes and Charges",
	"Purchase Taxes and Charges Template",
	"Bank",
	"Bank Account",
	"Mode of Payment",
	"Mode of Payment Account",
	"Purchase Taxes and Charges",
	"Item Tax Template",
	"Item Tax Template Detail",
	"Item Default",
	"Property Setter",
	"GL Entry",
	"Stock Ledger Entry",
	"Payment Ledger Entry",
	"Bin",
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"Material Request",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
	"Payment Entry",
	"Journal Entry",
	"Repost Item Valuation",
)

COMPANY_BOOTSTRAP = {
	"Company", "Account", "Cost Center", "Warehouse",
	"Sales Taxes and Charges Template", "Sales Taxes and Charges",
	"Purchase Taxes and Charges Template", "Purchase Taxes and Charges",
	"Item Tax Template", "Item Tax Template Detail",
}


def snapshot() -> dict:
	counts = {dt: frappe.db.count(dt) for dt in WATCHED}
	counts["default company"] = frappe.db.get_single_value("Global Defaults", "default_company")
	counts["demo company"] = frappe.db.get_single_value("Global Defaults", "demo_company")
	if frappe.db.exists("DocType", "GST Settings"):  # India (india_compliance)
		counts["SEZ/overseas enabled"] = frappe.db.get_single_value("GST Settings", "enable_overseas_transactions")
	return counts


def made_up_gstin_address(company: str) -> str | None:
	return frappe.db.get_value(
		"Address", {"address_title": f"{company} (demo, fictitious GSTIN)", "gstin": ["is", "set"]}, "name"
	)


def run(
	country: str | None = None,
	pack: str | None = None,
	size: str = "small",
	seed: int = 11,
	end_date: str | None = None,
	use_wizard_company: bool = False,
	unregistered: bool = False,
	strict_site_restore: bool = False,
):
	from osduo_demo_gen import service

	before = snapshot()
	if not country:
		raise ValueError('pass the country explicitly, e.g. "country": "IN"')
	run_doc = service.install(
		pack,
		size,
		int(seed),
		end_date,
		use_wizard_company=use_wizard_company,
		force=True,
		unregistered=unregistered,
		country=country,
	)
	_, checks = service.verify(run_doc.name)
	failed = [c for c in checks if not c.ok]
	if run_doc.params.get("fictitious_gstin"):  # India wizard mode: the made-up GSTIN address
		made_up = made_up_gstin_address(run_doc.doc.company)
		print(f"  {'ok  ' if made_up else 'FAIL'} made-up GSTIN address: {made_up or 'missing'}")
		failed += [] if made_up else ["made-up GSTIN address"]
	for c in checks:
		print(f"  {'ok  ' if c.ok else 'FAIL'} {c.name}: {c.detail}")

	service.uninstall(run_doc.name, confirmed=True)
	_, cleanup = service.verify(run_doc.name)
	failed.extend(check for check in cleanup if not check.ok)
	for check in cleanup:
		print(f"  {'ok  ' if check.ok else 'FAIL'} {check.name}: {check.detail}")
	after = snapshot()
	changed = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
	if not strict_site_restore and not use_wizard_company:
		retained = {k: changed.pop(k) for k in sorted(COMPANY_BOOTSTRAP & changed.keys()) if after[k] > before[k]}
		if retained:
			print("Company shell and bootstrap retention (before, after):", retained)
	if changed:
		print("Changed by install + uninstall:", changed)
	else:
		print("All watched counts outside expected company bootstrap retention match")

	if failed or changed:
		raise AssertionError(
			f"smoke test failed: {len(failed)} verify checks failed, {len(changed)} counts changed"
		)
	print("smoke test passed")
