import frappe


def before_install():
	if "erpnext_demo_gen" in frappe.get_installed_apps():
		frappe.throw("OSDuo DemoGen requires a fresh site without the upstream DemoGen app.")
	for doctype in ("Demo Data Run", "Demo Data Record"):
		if frappe.db.exists("DocType", doctype):
			frappe.throw(f"{doctype} already exists. Install OSDuo DemoGen on a fresh site.")


def before_uninstall():
	from osduo_demo_gen.coordinator import authorized, require_idle
	from osduo_demo_gen.registry import active_runs

	if authorized():
		frappe.throw("Disable OSDuo DemoGen in site configuration before uninstalling the app.")
	require_idle()
	if active_runs():
		frappe.throw("Remove active demo runs before uninstalling OSDuo DemoGen.")
