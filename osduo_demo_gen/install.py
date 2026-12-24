import frappe


def after_install():
	"""Apply demo-site defaults so generation works without manual prerequisite edits."""
	from osduo_demo_gen import coordinator

	try:
		changes = configure_demo_site()
	except coordinator.DemoDataError as e:
		# Never fail app installation on an unfixable integration; report it clearly.
		frappe.log_error("OSDuo DemoGen: manual integration review needed after install")
		frappe.errprint(f"OSDuo DemoGen: {e}")
		return
	for line in changes:
		frappe.errprint(f"OSDuo DemoGen: {line}")
	if changes:
		frappe.errprint("Restart Bench processes so site configuration takes effect in long-lived workers.")


def configure_demo_site():
	"""Authorize this site and clear the integration settings that block DemoGen.

	Intended for dedicated demo/trial/test instances. Set
	`osduo_demo_gen_auto_configure = 0` in site_config before installing to opt out.
	Re-runnable via `bench --site SITE demo-gen configure`, e.g. after installing
	HRMS/CRM, running `bench migrate`, or restoring standard notifications.
	"""
	from osduo_demo_gen import coordinator

	if frappe.conf.get("osduo_demo_gen_auto_configure") in (0, "0", False):
		return []

	changes = []
	if not coordinator.authorized():
		from frappe.installer import update_site_config

		update_site_config("osduo_demo_gen_enabled", 1)
		frappe.conf["osduo_demo_gen_enabled"] = 1
		changes.append("osduo_demo_gen_enabled = 1 in site_config.json")

	for blocker in coordinator.integration_blockers():
		if blocker.action == "manual":
			continue
		if blocker.action == "delete":
			frappe.db.delete(blocker.doctype, {"name": blocker.name})
			detail = "removed"
		elif blocker.action == "single":
			frappe.db.set_single_value(blocker.doctype, blocker.name, blocker.value)
			detail = f"{blocker.name} = {blocker.value}"
		else:
			frappe.db.set_value(blocker.doctype, blocker.name, blocker.field, blocker.value, update_modified=False)
			detail = f"{blocker.field} = {blocker.value}"
		changes.append(f"{blocker.doctype} {blocker.name}: {detail}")

	if changes:
		frappe.db.commit()
	coordinator.check_integrations()
	return changes


def before_install():
	if "erpnext_demo_gen" in frappe.get_installed_apps():
		frappe.throw("OSDuo DemoGen requires a fresh site without the upstream DemoGen app.")
	for doctype in ("Demo Data Run", "Demo Data Record"):
		if frappe.db.exists("DocType", doctype):
			frappe.throw(f"{doctype} already exists. Install OSDuo DemoGen on a fresh site.")


def check_companion_install(app):
	if app == "erpnext_demo_gen":
		frappe.throw("Upstream DemoGen shares registry DocTypes with OSDuo DemoGen and cannot be co-installed.")


def before_uninstall():
	from osduo_demo_gen.coordinator import authorized, require_idle
	from osduo_demo_gen.registry import active_runs

	if authorized():
		frappe.throw("Disable OSDuo DemoGen in site configuration before uninstalling the app.")
	require_idle()
	if active_runs():
		frappe.throw("Remove active demo runs before uninstalling OSDuo DemoGen.")
