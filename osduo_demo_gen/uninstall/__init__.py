"""Backed-up cleanup from the ownership registry."""

from pathlib import Path

import frappe

from osduo_demo_gen.coordinator import DemoDataError
from osduo_demo_gen.jobs import inline_jobs
from osduo_demo_gen.uninstall.tier_a import outside_references, remove_transactions

OWNED_STATES = ("Created", "Submitted", "Cancelled", "Skipped")


def owned_records(run):
	return [r for r in run.records(states=OWNED_STATES, reverse=True) if r.ref_name and r.ref_doctype]


def replaced(record):
	created = frappe.db.get_value(record.ref_doctype, record.ref_name, "creation")
	return bool(created and record.creation and created > record.creation)


def preview(run):
	from collections import Counter

	owned = owned_records(run)
	owned_names = {(r.ref_doctype, r.ref_name) for r in owned}
	conflicts = []
	for r in owned:
		if replaced(r):
			conflicts.append(f"{r.ref_doctype} {r.ref_name}: a newer record now uses this registered name")
			continue
		if r.ref_doctype in ("Customer", "Supplier", "Lead") and frappe.db.exists(r.ref_doctype, r.ref_name):
			try:
				check_party_children(r.ref_doctype, r.ref_name, owned_names)
			except frappe.LinkExistsError as e:
				conflicts.append(f"{r.ref_doctype} {r.ref_name}: {e}")
		meta = frappe.get_meta(r.ref_doctype)
		# Check Kamra's linked bills and ledgers together before deleting
		# any of them. A manual reference can retain the whole run.
		kamra_owned = run.params.get("kamra_enabled") and meta.module == "Kamra"
		if r.ref_doctype == "Company" or not (meta.is_submittable or kamra_owned):
			continue
		if frappe.db.exists(r.ref_doctype, r.ref_name):
			refs = outside_references(frappe.get_doc(r.ref_doctype, r.ref_name), owned_names)
			if refs:
				conflicts.append(f"{r.ref_doctype} {r.ref_name}: {', '.join(refs[:3])}")
	if run.doc.company:
		stock = frappe.get_all(
			"Stock Ledger Entry", filters={"company": run.doc.company, "is_cancelled": 0},
			fields=["item_code", "warehouse", "voucher_type", "voucher_no"], distinct=True,
		)
		demo_pairs, other_pairs = set(), set()
		for row in stock:
			pairs = demo_pairs if (row.voucher_type, row.voucher_no) in owned_names else other_pairs
			pairs.add((row.item_code, row.warehouse))
		conflicts.extend(f"Shared stock ledger: {item} at {warehouse}" for item, warehouse in sorted(demo_pairs & other_pairs))
	return {
		"run": run.name,
		"company": run.doc.company,
		"owned": dict(Counter(r.ref_doctype for r in owned)),
		"reused": dict(Counter(r.ref_doctype for r in run.records(states=("Reused",)))),
		"conflicts": conflicts,
		"backup": "required",
		"company_shell_retained": not run.params.get("use_wizard_company"),
	}


def uninstall_run(run, log=print):
	from frappe.utils.backups import new_backup

	from osduo_demo_gen.registry import Run

	conflicts = preview(run)["conflicts"]
	if conflicts:
		raise DemoDataError("Removal blocked by external references:\n" + "\n".join(conflicts[:20]))
	backup = new_backup(ignore_files=True, ignore_conf=True, force=True)
	if not backup.backup_path_db or not Path(backup.backup_path_db).is_file() or not Path(backup.backup_path_db).stat().st_size:
		raise DemoDataError("Removal requires a successful database backup.")
	log(f"Database backup: {backup.backup_path_db}")
	run.set_status("Uninstalling", error="")
	try:
		with inline_jobs():
			kept_transactions = remove_transactions(run, log)
			if kept_transactions:
				raise DemoDataError("Removal encountered new references; refer to Demo Data Record.")
			restore_settings(run)
			conflicts = delete_registered(run, log)
	except KeyboardInterrupt as e:
		frappe.db.rollback()
		Run(run.name).set_status("Removal Failed", error="Interrupted; retry removal.")
		raise DemoDataError(f"Removal of {run.name} was interrupted.") from e
	except Exception as e:
		frappe.db.rollback()
		run.set_status("Removal Failed", error=frappe.get_traceback())
		raise DemoDataError(f"Removal of {run.name} failed: {e}") from e

	if conflicts:
		run.set_status("Removal Failed", error="\n".join(conflicts), totals=True)
		for conflict in conflicts:
			log(f"Retained: {conflict}")
	else:
		from osduo_demo_gen.setup.shell import footprint

		if run.doc.company and not run.params.get("use_wizard_company") and frappe.db.exists("Company", run.doc.company):
			try:
				run.update_params(shell_footprint=footprint(run.doc.company))
			except DemoDataError as e:
				log(f"Company shell will not be eligible for reuse: {e}")
		run.set_status("Uninstalled", error="", totals=True)
	return conflicts


def restore_settings(run):
	from osduo_demo_gen.setup.company import set_default_company

	company = run.doc.company
	default = frappe.db.get_single_value("Global Defaults", "default_company")
	if company and default == company and not run.params.get("use_wizard_company"):
		previous = run.params.get("previous_default_company")
		if previous and not frappe.db.exists("Company", previous):
			previous = None
		set_default_company(previous)

	if company and frappe.db.exists("Company", company):
		banking = run.params.get("banking") or {}
		if banking.get("set_default_bank") and frappe.db.get_value("Company", company, "default_bank_account") == banking.get("bank_ledger"):
			frappe.db.set_value("Company", company, "default_bank_account", banking.get("previous_default_bank"))
		mode_rows = {**(run.params.get("company_mode_rows") or {}), **(banking.get("mode_rows") or {})}
		for name, account in mode_rows.items():
			frappe.db.delete("Mode of Payment Account", {"name": name, "company": company, "default_account": account})
		current = frappe.db.get_value("Company", company, ["gstin", "gst_category"], as_dict=True) if run.params.get("company_fields_after") else None
		if current and current == run.params.get("company_fields_after"):
			frappe.db.set_value("Company", company, run.params["company_fields_before"])
		operating = run.params.get("demo_operating_cost_account")
		if operating and frappe.db.get_value("Company", company, "default_operating_cost_account") == operating:
			frappe.db.set_value("Company", company, "default_operating_cost_account", None)

	for field, value in (run.params.get("gst_settings") or {}).items():
		if frappe.db.get_single_value("GST Settings", field) == 1:
			frappe.db.set_single_value("GST Settings", field, value)
	frappe.db.commit()


def delete_registered(run, log):
	skipped = []
	records = sorted(owned_records(run), key=lambda row: row.ref_doctype != "Opportunity")
	owned = {(row.ref_doctype, row.ref_name) for row in records}
	party_children = []
	for rec in records:
		doctype, name = rec.ref_doctype, rec.ref_name
		if replaced(rec):
			skipped.append(f"{doctype} {name}: a newer record now uses this registered name.")
			continue
		if not frappe.db.exists(doctype, name):
			run.set_record_state(rec.name, "Deleted")
		elif doctype == "Company":
			# ERPNext's Company.on_trash deletes unregistered rows by company,
			# including manually created accounts, departments and budgets.
			run.set_record_state(rec.name, "Retained", "Company and implicit setup retained for safe removal.")
			log(f"Retained company shell and implicit setup: {name}")
		elif doctype in ("Address", "Contact") and rec.plan_key.startswith("party:"):
			party_children.append(rec)
		elif not frappe.get_meta(doctype).is_submittable:
			try:
				if doctype == "Fiscal Year" and fiscal_year_in_use(name):
					raise frappe.LinkExistsError("Active accounting entries use this fiscal year.")
				if doctype in ("Customer", "Supplier", "Lead"):
					check_party_children(doctype, name, owned)
				references = outside_references(frappe.get_doc(doctype, name), owned)
				if references:
					raise frappe.LinkExistsError("Referred to by " + ", ".join(references[:3]))
				frappe.delete_doc(doctype, name, ignore_permissions=True)
				run.set_record_state(rec.name, "Deleted")
			except frappe.ValidationError as e:
				frappe.db.rollback()
				frappe.local.message_log = []
				reason = frappe.utils.strip_html(str(e))[:200]
				run.set_record_state(rec.name, "Skipped", reason)
				skipped.append(f"{doctype} {name}: {reason}")
		frappe.db.commit()
	for record in party_children:
		if not frappe.db.exists(record.ref_doctype, record.ref_name):
			run.set_record_state(record.name, "Deleted")
		else:
			skipped.append(f"{record.ref_doctype} {record.ref_name}: still linked after party cleanup.")
	frappe.db.commit()
	return skipped


def check_party_children(doctype, name, owned):
	from frappe.model.delete_doc import get_dynamic_linked_docs, get_linked_docs

	links = frappe.get_all("Dynamic Link", filters={
		"link_doctype": doctype, "link_name": name, "parenttype": ["in", ("Address", "Contact")],
	}, fields=["parenttype", "parent"])
	for link in links:
		if (link.parenttype, link.parent) not in owned:
			raise frappe.LinkExistsError(f"Unregistered {link.parenttype} {link.parent} links to this party.")
		child = frappe.get_doc(link.parenttype, link.parent)
		references = get_linked_docs(child) + get_dynamic_linked_docs(child)
		if any((row.link_doctype, row.link_name) not in owned for row in child.links) or any(
			(row["reference_doctype"], row["reference_docname"]) not in owned for row in references
		):
			raise frappe.LinkExistsError(f"{link.parenttype} {link.parent} has references outside this party.")


def fiscal_year_in_use(name):
	start, end = frappe.db.get_value("Fiscal Year", name, ["year_start_date", "year_end_date"])
	filters = {"posting_date": ["between", [start, end]], "is_cancelled": 0}
	companies = frappe.get_all("Fiscal Year Company", filters={"parent": name}, pluck="company")
	if companies:
		filters["company"] = ["in", companies]
	return frappe.db.exists("GL Entry", filters)
