"""Capability-checked adapters for optional ERPNext companion applications.

Optional apps are never a hard dependency. An adapter only declares itself
available when the app is installed and the exact DocTypes and fields it uses
are present. Otherwise it reports the missing prerequisite and generates no
documents, so a site without the companion app stays valid.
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
		"status": "Unimplemented: HRMS v16 is not installed in the acceptance Bench; its employee, "
		"attendance and payroll schemas have not been validated against this generator.",
	},
	"frappe_crm": {
		"app": "crm",
		"doctypes": {
			"CRM Lead": ("first_name",),
			"CRM Deal": ("organization", "lead", "status"),
		},
		"status": "Unimplemented: Frappe CRM is not installed in the acceptance Bench; its lead "
		"and deal schemas have not been validated against this generator.",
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
		ready = checks["installed"] and not checks["missing_doctypes"] and not checks["missing_fields"]
		reason = spec["status"]
		if checks["installed"] and not ready:
			reason = "Schema differs from the validated adapter; disabled."
		out[key] = {"ready": False, "reason": reason, **checks}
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
