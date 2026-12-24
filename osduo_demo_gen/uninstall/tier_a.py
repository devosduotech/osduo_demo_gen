"""Tier A uninstall: remove a run's transactions one by one, using the registry.

For demo data in a company the user keeps (--use-wizard-company), where ERPNext's
company-wide Transaction Deletion Record cannot be used.

    registry, newest first -> for each submitted or cancelled document:
        delete its ledger rows (GL, payment ledger, stock ledger, ...)
        -> delete the document and its child rows
    nothing is cancelled: no reversal entries, no reposts

A document is kept, and reported, when anything outside the run still refers to it
(e.g. a payment the user made against a demo invoice).

Afterwards: bins are recomputed for every item and warehouse the removed stock entries
touched; where the user's own stock entries follow the removed ones, valuation is
reposted from the earliest removed date.
"""

import frappe
from frappe.exceptions import LinkExistsError
from frappe.model.delete_doc import get_dynamic_linked_docs, get_linked_docs

# rows that belong to a voucher and go with it: (doctype, voucher type field, voucher no field)
VOUCHER_ROWS = (
	("GL Entry", "voucher_type", "voucher_no"),
	("Payment Ledger Entry", "voucher_type", "voucher_no"),
	("Advance Payment Ledger Entry", "voucher_type", "voucher_no"),
	("Stock Ledger Entry", "voucher_type", "voucher_no"),
	("Serial and Batch Bundle", "voucher_type", "voucher_no"),
	("Repost Item Valuation", "voucher_type", "voucher_no"),
)
# references that never block removal: ledger rows go with their voucher, logs follow the document
IGNORED_REFERENCES = {
	"Version",
	"Comment",
	"Deleted Document",
	"Transaction Deletion Record Details",
}


class StockTouch:
	"""Item and warehouse pairs whose stock entries were removed, with the earliest posting."""

	def __init__(self):
		self.earliest = {}

	def add(self, item_code, warehouse, posting_datetime):
		key = (item_code, warehouse)
		if key not in self.earliest or posting_datetime < self.earliest[key]:
			self.earliest[key] = posting_datetime


def outside_references(doc, run_docs: set) -> list[str]:
	refs = get_linked_docs(doc) + get_dynamic_linked_docs(doc)
	ledger_fields = {dt: (type_field, no_field) for dt, type_field, no_field in VOUCHER_ROWS}
	external = set()
	if doc.doctype not in ledger_fields:
		# Frappe excludes several activity/attachment types from its link
		# checks. Preserve manually attached material rather than cascading it.
		for doctype, filters in (
			("Comment", {"reference_doctype": doc.doctype, "reference_name": doc.name, "comment_type": "Comment"}),
			("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name}),
			("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name}),
		):
			if related := frappe.db.exists(doctype, filters):
				external.add(f"{doctype} {related}")
	for row in refs:
		doctype, name = row["reference_doctype"], row["reference_docname"]
		if doctype in IGNORED_REFERENCES or (doctype, name) in run_docs:
			continue
		if doctype == "Bin" and doc.doctype == "Item" and generated_empty_bin(name, doc.name, run_docs):
			continue
		if doctype in ledger_fields:
			voucher = frappe.db.get_value(doctype, name, ledger_fields[doctype])
			if voucher and (tuple(voucher) in run_docs or tuple(voucher) == (doc.doctype, doc.name)):
				continue
		external.add(f"{doctype} {name}")
	return sorted(external)


def generated_empty_bin(name, item, owned):
	row = frappe.db.get_value("Bin", name, ["item_code", "warehouse", "actual_qty"], as_dict=True)
	return (
		row and row.item_code == item and not row.actual_qty
		and ("Warehouse", row.warehouse) in owned
		and not frappe.db.exists("Stock Ledger Entry", {"item_code": item, "warehouse": row.warehouse})
	)


def remove_transaction(doctype: str, name: str, run_docs: set, stock: StockTouch):
	"""Delete a submitted or cancelled document with its ledger rows; raise LinkExistsError if referenced."""
	doc = frappe.get_doc(doctype, name)
	blockers = outside_references(doc, run_docs)
	if blockers:
		raise LinkExistsError(f"referred to by {', '.join(blockers[:3])}")

	for row in frappe.get_all(
		"Stock Ledger Entry",
		filters={"voucher_type": doctype, "voucher_no": name},
		fields=["item_code", "warehouse", "posting_datetime"],
	):
		stock.add(row.item_code, row.warehouse, row.posting_datetime)

	for ledger, type_field, no_field in VOUCHER_ROWS:
		if frappe.db.table_exists(ledger):
			filters = {type_field: doctype, no_field: name}
			if ledger in ("Serial and Batch Bundle", "Repost Item Valuation"):
				for child_name in frappe.get_all(ledger, filters=filters, pluck="name"):
					child = frappe.get_doc(ledger, child_name)
					if refs := outside_references(child, run_docs | {(doctype, name)}):
						raise LinkExistsError(f"{ledger} {child_name} is referred to by {', '.join(refs[:3])}")
					hard_delete(child)
			else:
				frappe.db.delete(ledger, filters)
	hard_delete(doc)


def hard_delete(doc):
	"""Remove a document and its child rows, even when submitted.

	Skips the submitted-document check, as Transaction Deletion Record does, and also
	removes the logs that follow the document.
	"""
	for df in doc.meta.get_table_fields():
		frappe.db.delete(df.options, {"parent": doc.name, "parenttype": doc.doctype})
	frappe.db.delete(doc.doctype, {"name": doc.name})
	frappe.db.delete("Version", {"ref_doctype": doc.doctype, "docname": doc.name})
	frappe.db.delete("Comment", {"reference_doctype": doc.doctype, "reference_name": doc.name})


def settle_stock(company: str, stock: StockTouch, log=print):
	"""Bring bins and valuation back in line after stock entries were removed.

	Where entries of other documents remain for an item and warehouse, valuation and
	the bin's actual quantity are reposted from the earliest removed entry, and the
	bin's reserved and ordered quantities are recomputed. Where none remain, the bin
	is deleted, as Transaction Deletion Record does; a stale bin would block deleting
	the item and the warehouse. (ERPNext's repost_stock is not used for the actual
	quantity: in v16 it only queues a repost from 1900-01-01.)
	"""
	from erpnext.controllers.stock_controller import create_repost_item_valuation_entry
	from erpnext.stock.stock_balance import repost_stock

	from osduo_demo_gen.service import process_reposts

	reposts = 0
	for (item_code, warehouse), earliest in sorted(stock.earliest.items()):
		if not frappe.db.exists("Stock Ledger Entry", {"item_code": item_code, "warehouse": warehouse}):
			frappe.db.delete("Bin", {"item_code": item_code, "warehouse": warehouse})
			continue
		create_repost_item_valuation_entry(
			{
				"based_on": "Item and Warehouse",
				"item_code": item_code,
				"warehouse": warehouse,
				"posting_date": earliest.date(),
				"posting_time": earliest.time(),
				"company": company,
				"allow_zero_rate": 1,
			}
		)
		repost_stock(item_code, warehouse, only_bin=True)
		reposts += 1
	frappe.db.commit()
	if reposts:
		log(f"Reposting {reposts} item and warehouse pair(s) that also hold non-demo stock entries")
		process_reposts(company, log)


def is_transaction(doctype: str) -> bool:
	return bool(frappe.get_meta(doctype).is_submittable)


def run_documents(run) -> set:
	rows = frappe.get_all(
		"Demo Data Record",
		filters={"run": run.name, "state": ["in", ("Created", "Submitted", "Cancelled", "Skipped")]},
		fields=["ref_doctype", "ref_name"],
	)
	return {(r.ref_doctype, r.ref_name) for r in rows}


def refresh_company_sales(company: str):
	"""Company dashboards cache monthly sales; recompute without the removed invoices."""
	try:
		from erpnext.setup.doctype.company.company import (
			update_company_current_month_sales,
			update_company_monthly_sales,
		)

		update_company_current_month_sales(company)
		update_company_monthly_sales(company)
	except Exception:
		frappe.log_error("osduo_demo_gen: could not refresh company sales history")


def remove_transactions(run, log=print) -> list[tuple]:
	"""Tier A for every transaction of the run, newest first. Returns kept (record, doctype, name, reason)."""
	run_docs = run_documents(run)
	stock = StockTouch()
	from osduo_demo_gen.dates import to_datetime

	for item, warehouse, posting in run.params.get("removal_stock", ()):
		stock.add(item, warehouse, to_datetime(posting))
	kept = []
	removed = 0
	from osduo_demo_gen.progress import Progress
	from osduo_demo_gen.uninstall import replaced

	records = [
		rec
		for rec in run.records(states=("Created", "Submitted", "Cancelled", "Skipped"), reverse=True)
		if rec.ref_doctype and rec.ref_name and is_transaction(rec.ref_doctype)
	]
	progress = Progress(len(records), log, "transactions removed")
	for i, rec in enumerate(records, 1):
		progress.update(i)
		doctype, name = rec.ref_doctype, rec.ref_name
		if not frappe.db.exists(doctype, name):
			run.set_record_state(rec.name, "Deleted")
			continue
		try:
			if replaced(rec):
				raise LinkExistsError("a newer record now uses this registered name")
			remove_transaction(doctype, name, run_docs, stock)
			if stock.earliest:
				run.update_params(removal_stock=[
					(item, warehouse, str(posting)) for (item, warehouse), posting in sorted(stock.earliest.items())
				])
			run.set_record_state(rec.name, "Deleted")
			frappe.db.commit()
			removed += 1
		except LinkExistsError as e:
			frappe.db.rollback()
			run.set_record_state(rec.name, "Skipped", str(e))
			frappe.db.commit()
			kept.append((rec.name, doctype, name, str(e)))
			# Its predecessors may still be referenced by the document just retained.
			run_docs.discard((doctype, name))
	log(f"Removed {removed} transactions one by one (tier A)")
	settle_stock(run.doc.company, stock, log)
	run.update_params(removal_stock=[])
	refresh_company_sales(run.doc.company)
	frappe.db.commit()
	return kept
