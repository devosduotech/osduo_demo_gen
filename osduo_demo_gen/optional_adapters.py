"""Capability-checked adapters for optional ERPNext companion applications.

Optional apps are never a hard dependency. Installation and schema inspection
are reported separately from whether generation is implemented.
"""

import frappe

ADAPTERS = {
	"kamra": {
		"app": "kamra",
		"doctypes": {
			"Property": ("property_name", "business_date"),
			"Floor": ("property", "floor_name"),
			"Room Type": ("room_type_code", "base_price"),
			"Room": ("room_type", "room_number"),
			"Rate Plan": ("modifier_type", "modifier_value"),
			"Guest": ("first_name",),
			"Reservation": ("guest", "room", "rate_plan", "check_in_date", "check_out_date"),
			"Folio": ("reservation", "charges", "payments", "invoice_number"),
			"Folio Charge": (),
			"Folio Payment": (),
			"Folio Ledger Entry": ("folio", "source_doctype", "source_name"),
		},
		"status": "The India hotel pack automatically creates core PMS demo data on sites with Kamra installed.",
		"implemented": True,
	},
	"hrms": {
		"app": "hrms",
		"doctypes": {
			"Employee": ("employee_name", "company", "date_of_joining", "status"),
			"Department": ("department_name", "company"),
			"Designation": ("designation_name",),
		},
		"status": "HRMS demo data generation is not implemented in this release.",
	},
	"frappe_crm": {
		"app": "crm",
		"doctypes": {
			"CRM Lead": ("first_name",),
			"CRM Deal": ("organization", "lead", "status"),
		},
		"status": "Frappe CRM demo data generation is not implemented in this release. "
		"Standard ERPNext CRM generation is supported.",
	},
}


def schema_checks(app, doctypes):
	installed = frappe.get_installed_apps()
	checks = {"installed": app in installed, "missing_doctypes": [], "missing_fields": []}
	for doctype, fields in doctypes.items():
		if not frappe.db.exists("DocType", doctype):
			checks["missing_doctypes"].append(doctype)
			continue
		meta = frappe.get_meta(doctype)
		checks["missing_fields"].extend(f"{doctype}.{field}" for field in fields if not meta.has_field(field))
	return checks


def report():
	"""Inspected capability status for each optional application."""
	out = {}
	for key, spec in ADAPTERS.items():
		checks = schema_checks(spec["app"], spec["doctypes"])
		ready = (
			spec.get("implemented", False) and checks["installed"]
			and not (checks["missing_doctypes"] or checks["missing_fields"])
		)
		out[key] = {"ready": ready, "reason": spec["status"], **checks}
	return out


def missing_capabilities(plan):
	"""Report optional-app DocTypes requested by a plan but unavailable on this site."""
	errors = []
	for key, spec in ADAPTERS.items():
		requested = {step.doctype for step in plan} & set(spec["doctypes"])
		if not requested:
			continue
		state = report()[key]
		if not state["ready"]:
			reason = state["reason"]
			if spec.get("implemented"):
				missing = state["missing_doctypes"] + state["missing_fields"]
				reason = f"Missing schema: {', '.join(missing)}" if state["installed"] else f"Install {spec['app']}."
			errors.append(f"Optional adapter {key} is not available: {reason}")
	return errors
