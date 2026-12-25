"""Runtime prerequisites for standard ERPNext industry builders."""

import frappe


def missing_capabilities(plan):
	errors = []
	doctypes = {step.doctype for step in plan}
	missing = sorted(dt for dt in doctypes if not frappe.db.exists("DocType", dt))
	if missing:
		errors.append("Required DocTypes unavailable: " + ", ".join(missing))
	if any(step.builder.startswith("kamra_") for step in plan):
		from osduo_demo_gen.hooks import _KAMRA_SIDE_EFFECTS
		from osduo_demo_gen.optional_adapters import missing_capabilities as optional_capabilities

		errors.extend(optional_capabilities(plan))
		hooks = frappe.get_doc_hooks()
		if any(
			"osduo_demo_gen.registry.capture_insert" not in hooks.get(dt, {}).get("after_insert", ())
			for dt in _KAMRA_SIDE_EFFECTS
		):
			errors.append("Kamra registry hooks are not loaded. Clear the site cache and restart Bench before generating.")
	if "Batch" in doctypes and not frappe.db.get_single_value("Stock Settings", "enable_serial_and_batch_no_for_item"):
		errors.append("Enable Activate Serial / Batch No for Item in Stock Settings for this batch scenario.")
	if "Job Card" in doctypes and not frappe.db.get_single_value("Manufacturing Settings", "enable_operations_and_job_cards"):
		errors.append("Enable Operations and Job Cards in Manufacturing Settings for this production scenario.")
	if "POS Invoice" in doctypes and frappe.db.get_single_value("POS Settings", "invoice_type") != "POS Invoice":
		errors.append("Set Invoice Type to POS Invoice in POS Settings for this native POS scenario.")
	if "Subcontracting Order" in doctypes and frappe.db.get_single_value(
		"Buying Settings", "auto_create_subcontracting_order"
	):
		errors.append("Disable automatic creation of Subcontracting Orders in Buying Settings; this scenario creates its own.")
	items_requiring_inspection = any(
		step.doctype == "Item" and (step.params.get("inspect_purchase") or step.params.get("inspect_delivery"))
		for step in plan
	)
	if items_requiring_inspection and not frappe.db.get_single_value(
		"Stock Settings", "allow_to_make_quality_inspection_after_purchase_or_delivery"
	):
		errors.append(
			"Enable Allow to Make Quality Inspection After Purchase or Delivery in Stock Settings "
			"for this incoming/outgoing inspection scenario."
		)
	return errors
