"""Eligibility of a company retained by a successful registry-only cleanup."""

import hashlib
import json

import frappe
from frappe.model.delete_doc import get_dynamic_linked_docs, get_linked_docs

from osduo_demo_gen.coordinator import DemoDataError


def footprint(company):
	doc = frappe.get_doc("Company", company)
	references = get_linked_docs(doc) + get_dynamic_linked_docs(doc)
	keys = sorted({(row["reference_doctype"], row["reference_docname"]) for row in references})
	records = []
	for doctype, name in keys:
		meta = frappe.get_meta(doctype)
		if meta.is_virtual:
			raise DemoDataError(f"Cannot establish a shell baseline with a virtual reference: {doctype} {name}.")
		if meta.issingle:
			value = frappe.db.get_singles_dict(doctype)
		else:
			value = frappe.db.get_value(doctype, name, ["creation", "modified"], as_dict=True)
		records.append((doctype, name, value))
	payload = json.dumps([doc.as_dict(), records], default=str, sort_keys=True)
	return hashlib.sha256(payload.encode()).hexdigest()


def check_shell(params):
	from osduo_demo_gen.setup.company import DEMO_LABEL

	company = params.get("company")
	if not company or params.get("use_wizard_company"):
		raise DemoDataError("Shell reuse requires an explicit demo company name and cannot use the wizard company.")
	if frappe.db.get_value("Company", company, "company_description") != DEMO_LABEL:
		raise DemoDataError("This company is not an identified retained DemoGen shell.")
	previous = frappe.get_all("Demo Data Run", filters={"company": company, "status": "Uninstalled"},
		fields=["params"], order_by="creation desc", limit=1)
	old = json.loads(previous[0].params) if previous and previous[0].params else {}
	if any(old.get(key) != params.get(key) for key in ("pack", "country", "home_state", "registration")):
		raise DemoDataError("The retained shell's pack or localization does not match.")
	if not old.get("shell_footprint") or old["shell_footprint"] != footprint(company):
		raise DemoDataError("The retained company has no matching cleanup baseline; use a new demo company.")
	for ledger in ("GL Entry", "Stock Ledger Entry", "Payment Ledger Entry"):
		if frappe.db.exists(ledger, {"company": company}):
			raise DemoDataError(f"The retained company has records in {ledger}; use a new demo company.")
