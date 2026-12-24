"""Capability-checked adapters for optional ERPNext companion applications.

Optional apps are never a hard dependency. Installation and schema inspection
are reported separately from whether generation is implemented.
"""

import frappe

ADAPTERS = {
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
		out[key] = {"ready": False, "reason": spec["status"], **checks}
	return out


def missing_capabilities(plan):
	"""Report optional-app DocTypes requested by a plan but unavailable on this site."""
	errors = []
	for key, spec in ADAPTERS.items():
		requested = {step.doctype for step in plan} & set(spec["doctypes"])
		if requested:
			state = report()[key]
			errors.append(f"Optional adapter {key} is not available: {state['reason']}")
	return errors
