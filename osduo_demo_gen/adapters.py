"""Runtime prerequisites for standard ERPNext industry builders."""

import frappe


def missing_capabilities(plan):
	errors = []
	doctypes = {step.doctype for step in plan}
	missing = sorted(dt for dt in doctypes if not frappe.db.exists("DocType", dt))
	if missing:
		errors.append("Required DocTypes unavailable: " + ", ".join(missing))
	if "Batch" in doctypes and not frappe.db.get_single_value("Stock Settings", "enable_serial_and_batch_no_for_item"):
		errors.append("Enable Activate Serial / Batch No for Item in Stock Settings for this batch scenario.")
	return errors
