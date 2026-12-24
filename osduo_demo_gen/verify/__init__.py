"""verify: check that an installed demo is internally consistent.

Each check returns a Check(name, ok, detail). The checks use ERPNext's own reports
where they exist (receivable and payable aging, stock balance, gross profit), so a
passing verify also means those screens work on the data.
"""

from dataclasses import dataclass

import frappe
from frappe.utils import flt

from osduo_demo_gen.dates import date_range, to_date
from osduo_demo_gen.registry import DONE_STATES, RESOLVED_STATES, Run

TOLERANCE = 1.0  # currency units; rounding across hundreds of documents

# documents a run creates itself; anything else of these types in the demo company is unregistered
REGISTERED_DOCTYPES = (
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"Material Request",
	"Stock Entry",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
	"Payment Entry",
	"Journal Entry",
)

# list views that should show data (screen coverage)
COVERAGE = {
	"Quotation": [("status", "Open"), ("status", "Ordered")],
	"Sales Order": [("status", "Completed"), ("status", "To Deliver and Bill")],
	"Delivery Note": [("docstatus", 1)],
	"Sales Invoice": [
		("status", "Paid"),
		("status", "Overdue"),
		("is_return", 1),
		("docstatus", 0),
		("docstatus", 2),
	],
	"Material Request": [("docstatus", 1)],
	"Purchase Order": [("status", "Completed")],
	"Purchase Receipt": [("docstatus", 1)],
	"Purchase Invoice": [("status", "Paid")],
	"Payment Entry": [("payment_type", "Receive"), ("payment_type", "Pay")],
}


@dataclass
class Check:
	name: str
	ok: bool
	detail: str = ""


def verify_run(run: Run) -> list[Check]:
	if run.doc.status == "Uninstalled":
		return verify_cleanup(run)
	company = run.doc.company
	if not (company and frappe.db.exists("Company", company)):
		return [Check("company exists", False, f"{company!r} not found")]
	start, end = date_range(to_date(run.params.end_date), run.params.months)
	ctx = frappe._dict(run=run, company=company, start=start, end=end, plan=None)
	checks = [Check("execution completed", run.doc.status == "Completed", run.doc.status)]
	for fn in (
		check_trial_balance,
		check_receivables,
		check_payables,
		check_stock,
		check_no_pending_reposts,
		check_taxes,
		check_registry,
		check_plan,
		check_industries,
		check_coverage,
		check_reports,
		check_banking,
		check_supplies,
	):
		try:
			result = fn(ctx)
		except Exception as e:
			result = Check(
				fn.__name__.removeprefix("check_").replace("_", " "), False, f"{type(e).__name__}: {e}"
			)
		checks.extend(result if isinstance(result, list) else [result])
	return checks


def verify_cleanup(run) -> list[Check]:
	from osduo_demo_gen.uninstall import replaced
	from osduo_demo_gen.uninstall.tier_a import VOUCHER_ROWS

	residual = []
	records = run.records(states=("Deleted",))
	for row in records:
		if row.ref_name and not replaced(row) and frappe.db.exists(row.ref_doctype, row.ref_name):
			residual.append(f"{row.ref_doctype} {row.ref_name}")
	vouchers = {}
	for row in records:
		if row.ref_name and frappe.get_meta(row.ref_doctype).is_submittable and not replaced(row):
			vouchers.setdefault(row.ref_doctype, set()).add(row.ref_name)
	unsettled = []
	for ledger, type_field, name_field in VOUCHER_ROWS:
		if not frappe.db.table_exists(ledger):
			continue
		for doctype, names in vouchers.items():
			count = frappe.db.count(ledger, {type_field: doctype, name_field: ["in", sorted(names)]})
			if count:
				unsettled.append(f"{ledger}: {count} rows for {doctype}")
	return [
		Check("removed registry records are absent", not residual, ", ".join(residual[:5]) or f"{len(records)} records checked"),
		Check("removed vouchers have no linked ledger rows", not unsettled, ", ".join(unsettled) or "no residual rows"),
	]


def check_plan(ctx) -> list[Check]:
	from collections import defaultdict

	from osduo_demo_gen.service import plan_for

	plan = plan_for(ctx.run)
	ctx.plan = plan
	done = ctx.run.done_map()
	records = defaultdict(set)
	for rec in ctx.run.records(states=RESOLVED_STATES):
		if rec.ref_name and frappe.db.exists(rec.ref_doctype, rec.ref_name):
			records[rec.plan_key].add((rec.ref_doctype, rec.ref_name))
	missing = [step.key for step in plan if not records[step.key]]
	duplicates = [step.key for step in plan if len(records[step.key]) > 1]
	wrong_type = [step.key for step in plan if any(dt != step.doctype for dt, _ in records[step.key])]
	broken = [step.key for step in plan if step.key in done and set(step.depends_on) - done.keys()]
	return [
		Check("all planned keys resolve once to the expected DocType", not (missing or duplicates or wrong_type),
			f"{len(plan)} steps; {len(missing)} missing, {len(duplicates)} duplicate, {len(wrong_type)} wrong DocType"
			+ (f": {', '.join((missing + duplicates + wrong_type)[:5])}" if missing or duplicates or wrong_type else "")),
		Check("plan dependencies resolve", not broken, ", ".join(broken[:5]) or "all existing plan dependencies resolve"),
	]


def check_industries(ctx) -> list[Check]:
	checks = []
	owned = {}
	for row in ctx.run.records(states=DONE_STATES):
		owned.setdefault(row.ref_doctype, set()).add(row.ref_name)
	if orders := owned.get("Work Order"):
		inconsistent = []
		unposted = []
		for name in sorted(orders):
			order = frappe.get_doc("Work Order", name)
			bom = frappe.get_doc("BOM", order.bom_no)
			entries = frappe.get_all("Stock Entry", filters={
				"work_order": name, "purpose": "Manufacture", "docstatus": 1,
			}, fields=["name", "fg_completed_qty"])
			reported = sum(flt(row.fg_completed_qty) for row in entries)
			if (
				bom.item != order.production_item
				or abs(reported - flt(order.produced_qty)) > 0.001
				or any(row.name not in owned.get("Stock Entry", ()) for row in entries)
			):
				inconsistent.append(name)
			for entry in entries:
				rows = frappe.get_all("Stock Ledger Entry", filters={
					"voucher_type": "Stock Entry", "voucher_no": entry.name, "is_cancelled": 0,
				}, fields=["item_code", "actual_qty", "stock_value_difference"])
				finished_qty = sum(flt(row.actual_qty) for row in rows if row.item_code == order.production_item)
				outputs = {row.item_code for row in rows if row.actual_qty > 0}
				scrap = {row.item_code for row in bom.secondary_items if row.secondary_item_type == "Scrap"}
				if (
					abs(finished_qty - flt(entry.fg_completed_qty)) > 0.001
					or not any(row.actual_qty < 0 and row.stock_value_difference < 0 for row in rows)
					or not any(row.item_code == order.production_item and row.stock_value_difference > 0 for row in rows)
					or not scrap <= outputs
				):
					unposted.append(entry.name)
		checks.append(Check("Work Orders, BOMs and manufactured quantities agree", not inconsistent,
			", ".join(inconsistent[:5]) or f"{len(orders)} Work Orders"))
		checks.append(Check("manufacturing posts component costs, finished quantities and planned scrap", not unposted,
			", ".join(unposted[:5]) or "manufacturing stock ledger reconciled"))
	expired = frappe.db.sql(
		"""select distinct sle.name from `tabStock Ledger Entry` sle
		left join `tabSerial and Batch Entry` e on e.parent = sle.serial_and_batch_bundle
		join `tabBatch` b on b.name = coalesce(nullif(e.batch_no, ''), sle.batch_no)
		where sle.company = %s and sle.is_cancelled = 0 and sle.actual_qty < 0
		and b.expiry_date is not null and b.expiry_date < sle.posting_date""",
		ctx.company,
	)
	if owned.get("Batch"):
		checks.append(Check("outward batch postings respect expiry", not expired,
			f"{len(expired)} expired outward rows" if expired else "all issued batches were within shelf life"))
	if inspections := owned.get("Quality Inspection"):
		done = ctx.run.done_map()
		expected = {
			done.get(step.key): "Accepted" if step.params["accepted"] else "Rejected"
			for step in (ctx.plan or ()) if step.builder == "demo_quality"
		}
		broken = []
		for name in sorted(inspections):
			doc = frappe.get_doc("Quality Inspection", name)
			if (
				doc.status not in ("Accepted", "Rejected")
				or (name in expected and doc.status != expected[name])
				or (doc.reference_type, doc.reference_name) == (None, None)
				or doc.reference_name not in owned.get(doc.reference_type, ())
			):
				broken.append(name)
		checks.append(Check("quality inspections have planned outcomes and generated sources", not broken,
			", ".join(broken[:5]) or f"{len(inspections)} inspections"))
	if batches := owned.get("Batch"):
		broken = []
		for name in sorted(batches):
			doc = frappe.get_doc("Batch", name)
			if (
				doc.item not in owned.get("Item", ())
				or not doc.expiry_date or not doc.manufacturing_date
				or to_date(doc.expiry_date) <= to_date(doc.manufacturing_date)
			):
				broken.append(name)
		checks.append(Check("batch dates and item ownership are valid", not broken,
			", ".join(broken[:5]) or f"{len(batches)} batches"))
		batch_sales = [step.key for step in (ctx.plan or ()) if step.builder == "demo_batch_sale"]
		if batch_sales:
			sales = ctx.run.done_map()
			untraced = []
			for key in batch_sales:
				voucher = sales.get(key)
				traced = voucher and frappe.db.sql(
					"""select out_batch.batch_no
					from `tabStock Ledger Entry` sale
					join `tabSerial and Batch Entry` out_batch on out_batch.parent = sale.serial_and_batch_bundle
					join `tabSerial and Batch Entry` built_batch on built_batch.batch_no = out_batch.batch_no
					join `tabStock Ledger Entry` built on built.serial_and_batch_bundle = built_batch.parent
					join `tabStock Entry` se on se.name = built.voucher_no and se.purpose = 'Manufacture'
					where sale.voucher_type = 'Sales Invoice' and sale.voucher_no = %s and sale.is_cancelled = 0
					and out_batch.qty < 0 and built_batch.qty > 0 and built.item_code = sale.item_code
					and built.company = sale.company and built.voucher_type = 'Stock Entry' and built.is_cancelled = 0
					and built.posting_datetime <= sale.posting_datetime
					and not exists (
						select 1 from `tabQuality Inspection` qi where qi.batch_no = out_batch.batch_no
						and qi.docstatus = 1 and qi.status = 'Rejected' and qi.report_date <= sale.posting_date
					)""",
					voucher,
				)
				if not traced or any(row[0] not in batches for row in traced):
					untraced.append(voucher or key)
			checks.append(Check("sold batches trace back to eligible manufactured receipts", not untraced,
				", ".join(untraced[:5]) or f"{len(batch_sales)} sales traced"))
	if tasks := owned.get("Task"):
		actual = frappe.get_all("Task", filters={"name": ["in", sorted(tasks)], "is_template": 0},
			fields=["name", "project", "template_task"])
		broken = [row.name for row in actual if row.project not in owned.get("Project", ()) or row.template_task not in tasks]
		checks.append(Check("tasks are attached to generated projects and templates", not broken,
			", ".join(broken[:5]) or f"{len(actual)} tasks"))
	if openings := owned.get("POS Opening Entry"):
		broken = []
		for name in sorted(openings):
			closing = frappe.db.get_value("POS Closing Entry", {"pos_opening_entry": name, "docstatus": 1}, "name")
			if closing not in owned.get("POS Closing Entry", ()) or frappe.db.get_value("POS Opening Entry", name, "status") != "Closed":
				broken.append(name)
				continue
			doc = frappe.get_doc("POS Closing Entry", closing)
			if any(abs(flt(row.expected_amount) - flt(row.closing_amount)) > 0.01 for row in doc.payment_reconciliation):
				broken.append(name)
		for name in sorted(owned.get("POS Invoice", ())):
			doc = frappe.get_doc("POS Invoice", name)
			amount = doc.rounded_total or doc.grand_total
			if (
				doc.consolidated_invoice not in owned.get("Sales Invoice", ())
				or abs(flt(doc.paid_amount) - flt(amount)) > 0.01
				or not frappe.db.exists("GL Entry", {"voucher_type": "Sales Invoice", "voucher_no": doc.consolidated_invoice, "is_cancelled": 0})
				or not frappe.db.exists("Stock Ledger Entry", {"voucher_type": "Sales Invoice", "voucher_no": doc.consolidated_invoice, "is_cancelled": 0})
			):
				broken.append(name)
		checks.append(Check("native POS sessions and payments reconcile to stock and GL vouchers", not broken,
			", ".join(broken[:5]) or f"{len(openings)} closed sessions"))
	if rules := owned.get("Pricing Rule"):
		from erpnext.accounts.doctype.pricing_rule.utils import get_applied_pricing_rules

		applied = set()
		for name in sorted(owned.get("POS Invoice", ())):
			doc = frappe.get_doc("POS Invoice", name)
			for row in doc.items:
				if flt(row.discount_percentage) > 0:
					applied.update(get_applied_pricing_rules(row.pricing_rules))
		missing = rules - applied
		checks.append(Check("POS promotions apply registered pricing rules", not missing,
			", ".join(sorted(missing)[:5]) or f"{len(rules)} rules applied"))
	if orders := owned.get("Production Plan"):
		unlinked = [name for name in sorted(orders) if not frappe.db.exists("Work Order", {"production_plan": name, "docstatus": 1})]
		checks.append(Check("production plans have submitted Work Orders", not unlinked, ", ".join(unlinked[:5]) or f"{len(orders)} plans"))
	if cards := owned.get("Job Card"):
		unlinked = []
		for name in sorted(cards):
			doc = frappe.get_doc("Job Card", name)
			if doc.work_order not in owned.get("Work Order", ()) or (
				doc.docstatus == 1 and (not doc.time_logs or flt(doc.total_completed_qty) <= 0)
			):
				unlinked.append(name)
		checks.append(Check("job cards link to Work Orders and retain completed time logs", not unlinked,
			", ".join(unlinked[:5]) or f"{len(cards)} cards"))
	if orders := owned.get("Subcontracting Order"):
		broken = []
		for name in sorted(orders):
			doc = frappe.get_doc("Subcontracting Order", name)
			receipt = frappe.db.sql(
				"""select sr.name, i.process_loss_qty from `tabSubcontracting Receipt` sr
				join `tabSubcontracting Receipt Item` i on i.parent = sr.name
				where sr.docstatus = 1 and i.subcontracting_order = %s""",
				name,
			)
			if doc.docstatus != 1 or not any(
				voucher in owned.get("Subcontracting Receipt", ()) and flt(loss) > 0
				and frappe.db.exists("Stock Ledger Entry", {"voucher_type": "Subcontracting Receipt",
					"voucher_no": voucher, "actual_qty": [">", 0], "is_cancelled": 0})
				for voucher, loss in receipt
			):
				broken.append(name)
		checks.append(Check("subcontracting receipts post stock and process loss", not broken,
			", ".join(broken[:5]) or f"{len(orders)} subcontracting orders"))
	if projects := owned.get("Project"):
		broken = []
		profitability = []
		bills_planned = "demo_service_invoice" in {step.builder for step in (ctx.plan or ())}
		for name in sorted(projects):
			expense = frappe.db.sql(
				"""select je.name from `tabJournal Entry` je
				join `tabJournal Entry Account` a on a.parent = je.name
				where je.company = %s and je.docstatus = 1 and a.project = %s limit 1""",
				(ctx.company, name),
			)
			timesheets = frappe.db.count("Timesheet", {"parent_project": name, "docstatus": 1})
			billing = frappe.db.count("Sales Invoice", {"project": name, "docstatus": 1})
			cost = frappe.db.sql(
				"""select i.parent from `tabPurchase Invoice Item` i
				join `tabPurchase Invoice` p on p.name = i.parent
				where p.docstatus = 1 and i.project = %s limit 1""",
				name,
			)
			if not (expense and timesheets and cost and (billing or not bills_planned)):
				broken.append(name)
			center = frappe.db.get_value("Project", name, "cost_center")
			if center:
				income, spending = frappe.db.sql(
					"""select coalesce(sum(case when a.root_type = 'Income' then g.credit - g.debit end), 0),
						coalesce(sum(case when a.root_type = 'Expense' then g.debit - g.credit end), 0)
					from `tabGL Entry` g join `tabAccount` a on a.name = g.account
					where g.company = %s and g.project = %s and g.cost_center = %s and g.is_cancelled = 0""",
					(ctx.company, name, center),
				)[0]
				if spending <= 0 or (bills_planned and income <= 0):
					broken.append(name)
				profitability.append(f"{name}: {flt(income - spending, 2):,.2f}")
		checks.append(Check("projects carry planned costs and billing with posted cost-centre activity", not broken,
			", ".join(broken[:5]) or f"{len(projects)} projects"))
		if profitability:
			checks[-1].detail += "; GL margin: " + ", ".join(profitability)
	if serials := owned.get("Serial No"):
		broken = []
		for name in sorted(serials):
			doc = frappe.get_doc("Serial No", name)
			if doc.item_code not in owned.get("Item", ()) or doc.company != ctx.company:
				broken.append(name)
		checks.append(Check("serial numbers belong to generated stock items", not broken,
			", ".join(broken[:5]) or f"{len(serials)} serial numbers"))
		imbalanced = frappe.db.sql(
			"""select e.serial_no from `tabSerial and Batch Entry` e
			join `tabStock Ledger Entry` sle on sle.serial_and_batch_bundle = e.parent
			where sle.company = %s and sle.is_cancelled = 0 and e.serial_no in %s
			group by e.serial_no having sum(e.qty) not in (0, 1) or max(abs(e.qty)) <> 1""",
			(ctx.company, sorted(serials)), pluck=True,
		)
		checks.append(Check("each serial reconciles to at most one available unit", not imbalanced,
			", ".join(imbalanced[:5]) or f"{len(serials)} serial numbers checked"))
	if bundles := owned.get("Serial and Batch Bundle"):
		broken = []
		for name in sorted(bundles):
			doc = frappe.get_doc("Serial and Batch Bundle", name)
			serials_in_bundle = [row.serial_no for row in doc.entries if row.serial_no]
			if (
				not doc.entries or doc.company != ctx.company or doc.item_code not in owned.get("Item", ())
				or abs(sum(flt(row.qty) for row in doc.entries) - flt(doc.total_qty)) > 0.001
				or len(serials_in_bundle) != len(set(serials_in_bundle))
			):
				broken.append(name)
		checks.append(Check("bundle quantities reconcile and serials do not repeat within a bundle", not broken,
			", ".join(broken[:5]) or f"{len(bundles)} bundles"))
	if assets := owned.get("Asset"):
		broken = []
		for name in sorted(assets):
			doc = frappe.get_doc("Asset", name)
			schedule_name = frappe.db.get_value("Asset Depreciation Schedule", {"asset": name, "docstatus": 1})
			schedule = frappe.get_doc("Asset Depreciation Schedule", schedule_name) if schedule_name else None
			journal = schedule.depreciation_schedule[0].journal_entry if schedule and schedule.depreciation_schedule else None
			fixed_account = doc.get_fixed_asset_account()
			capitalized = any(frappe.db.exists("GL Entry", {
				"voucher_type": doctype, "voucher_no": voucher, "account": fixed_account,
				"debit": [">", 0], "is_cancelled": 0,
			}) for doctype, voucher in (
				("Asset", name), ("Purchase Receipt", doc.purchase_receipt), ("Purchase Invoice", doc.purchase_invoice),
			) if voucher)
			moved = any(
				row.asset == name and row.target_location == doc.location
				for movement in owned.get("Asset Movement", ())
				for row in frappe.get_doc("Asset Movement", movement).assets
			)
			if (
				doc.docstatus != 1 or doc.purchase_receipt not in owned.get("Purchase Receipt", ())
				or doc.asset_category not in owned.get("Asset Category", ()) or not capitalized or not moved
				or journal not in owned.get("Journal Entry", ())
				or not frappe.db.exists("GL Entry", {"voucher_type": "Journal Entry", "voucher_no": journal,
					"is_cancelled": 0, "debit": [">", 0]})
			):
				broken.append(name)
		checks.append(Check("asset receipt, fixed-asset posting, movement and depreciation reconcile", not broken,
			", ".join(broken[:5]) or f"{len(assets)} assets"))
	if reconciliations := owned.get("Stock Reconciliation"):
		broken = []
		for name in sorted(reconciliations):
			doc = frappe.get_doc("Stock Reconciliation", name)
			if doc.docstatus != 1 or any(
				row.item_code not in owned.get("Item", ()) or flt(row.qty) <= 0 for row in doc.items
			):
				broken.append(name)
		checks.append(Check("stock reconciliations are submitted with generated items", not broken,
			", ".join(broken[:5]) or f"{len(reconciliations)} reconciliations"))
	if schedules := owned.get("Maintenance Schedule"):
		broken = []
		for name in sorted(schedules):
			doc = frappe.get_doc("Maintenance Schedule", name)
			if doc.docstatus != 1 or not doc.schedules or doc.customer not in owned.get("Customer", ()):
				broken.append(name)
		checks.append(Check("maintenance schedules have generated visit dates", not broken,
			", ".join(broken[:5]) or f"{len(schedules)} schedules"))
	if visits := owned.get("Maintenance Visit"):
		broken = []
		for name in sorted(visits):
			doc = frappe.get_doc("Maintenance Visit", name)
			consumption = frappe.db.exists("Stock Entry", {
				"docstatus": 1, "remarks": ["like", f"%{name}%"],
			})
			if (
				doc.docstatus != 1
				or doc.maintenance_schedule not in owned.get("Maintenance Schedule", ())
				or not any(row.work_done for row in doc.purposes)
				or not consumption
			):
				broken.append(name)
		checks.append(Check("maintenance visits link to schedules, work done and spare consumption", not broken,
			", ".join(broken[:5]) or f"{len(visits)} visits"))
	return checks


def _sum(sql: str, *args) -> float:
	return flt(frappe.db.sql(sql, args)[0][0])


# ---------------------------------------------------------------- ledgers
def check_trial_balance(ctx) -> Check:
	diff = _sum(
		"select sum(debit) - sum(credit) from `tabGL Entry` where company=%s and is_cancelled=0", ctx.company
	)
	return Check("trial balance balances", abs(diff) < TOLERANCE, f"debit - credit = {diff:,.2f}")


def _aging(ctx, party_type: str) -> Check:
	if party_type == "Customer":
		from erpnext.accounts.report.accounts_receivable.accounts_receivable import execute
	else:
		from erpnext.accounts.report.accounts_payable.accounts_payable import execute
	filters = frappe._dict(
		company=ctx.company,
		report_date=ctx.end,
		ageing_based_on="Due Date",
		calculate_ageing_with="Report Date",
		range="30, 60, 90, 120",
	)
	rows = [r for r in execute(filters)[1] if isinstance(r, dict)]
	report = sum(flt(r.get("outstanding")) for r in rows)
	doctype = "Sales Invoice" if party_type == "Customer" else "Purchase Invoice"
	invoices = _sum(
		f"select sum(outstanding_amount) from `tab{doctype}` where company=%s and docstatus=1", ctx.company
	)
	ledger = _sum(
		"""select sum(amount) from `tabPayment Ledger Entry`
		where company=%s and party_type=%s and delinked=0""",
		ctx.company,
		party_type,
	)
	ok = abs(report - invoices) < TOLERANCE and abs(invoices - ledger) < TOLERANCE
	label = "receivable" if party_type == "Customer" else "payable"
	return Check(
		f"{label} aging matches outstanding",
		ok,
		f"report {report:,.2f}, invoices {invoices:,.2f}, payment ledger {ledger:,.2f}",
	)


def check_receivables(ctx) -> Check:
	return _aging(ctx, "Customer")


def check_payables(ctx) -> Check:
	return _aging(ctx, "Supplier")


def check_stock(ctx) -> list[Check]:
	negative = _sum(
		"""select count(*) from `tabStock Ledger Entry`
		where company=%s and is_cancelled=0 and qty_after_transaction < 0""",
		ctx.company,
	)
	mismatched = frappe.db.sql(
		"""select b.item_code, b.warehouse, b.actual_qty,
			(select sle.qty_after_transaction from `tabStock Ledger Entry` sle
			 where sle.item_code=b.item_code and sle.warehouse=b.warehouse and sle.is_cancelled=0
			 order by sle.posting_datetime desc, sle.creation desc limit 1) as ledger_qty
		from tabBin b join tabWarehouse w on w.name=b.warehouse
		where w.company=%s
		having abs(ifnull(ledger_qty, 0) - b.actual_qty) > 0.001""",
		(ctx.company,),
	)
	bins = _sum(
		"select sum(b.stock_value) from tabBin b join tabWarehouse w on w.name=b.warehouse where w.company=%s",
		ctx.company,
	)
	accounts = frappe.get_all(
		"Account", {"company": ctx.company, "account_type": "Stock", "is_group": 0}, pluck="name"
	)
	gl = _sum(
		"select sum(debit-credit) from `tabGL Entry` where account in %s and is_cancelled=0",
		tuple(accounts) or ("",),
	)
	return [
		Check("no negative stock", not negative, f"{int(negative)} ledger rows below zero"),
		Check(
			"bin quantities match the stock ledger",
			not mismatched,
			", ".join(f"{i} @ {w}" for i, w, *_ in mismatched[:5]) or "all match",
		),
		Check(
			"stock value matches the stock account",
			abs(bins - gl) < TOLERANCE,
			f"bins {bins:,.2f}, GL {gl:,.2f}",
		),
	]


def check_no_pending_reposts(ctx) -> Check:
	n = frappe.db.count(
		"Repost Item Valuation",
		{"company": ctx.company, "status": ["in", ("Queued", "In Progress", "Failed")]},
	)
	return Check("no pending stock reposts", not n, f"{n} queued or failed")


def check_taxes(ctx) -> list[Check]:
	"""The country's tax checks, from the pack's locale.

	India: GST rows; US: Texas sales and use tax; UAE: VAT and the VAT 201 report;
	Germany: VAT and the UStVA totals.
	"""
	from osduo_demo_gen.locales import get_locale
	from osduo_demo_gen.packs import load_pack

	return get_locale(load_pack(ctx.run.params.pack)).tax_checks(ctx)


def check_registry(ctx) -> list[Check]:
	records = frappe.get_all(
		"Demo Data Record",
		filters={"run": ctx.run.name, "state": ["in", (*DONE_STATES, "Cancelled")]},
		fields=["ref_doctype", "ref_name"],
	)
	registered = {(r.ref_doctype, r.ref_name) for r in records}
	missing = [f"{dt} {name}" for dt, name in registered if not frappe.db.exists(dt, name)]
	unregistered = []
	for doctype in REGISTERED_DOCTYPES:
		for name in frappe.get_all(doctype, filters={"company": ctx.company}, pluck="name"):
			if (doctype, name) not in registered:
				unregistered.append(f"{doctype} {name}")
	gaps = ctx.run.gaps()
	checks = [
		Check(
			"registered documents exist", not missing, ", ".join(missing[:5]) or f"{len(registered)} checked"
		),
		Check("no failed or skipped plan steps", not gaps, ", ".join(gaps[:5]) or "none"),
	]
	if not ctx.run.params.get("use_wizard_company"):  # the wizard company also holds the user's own documents
		checks.insert(
			1,
			Check(
				"demo company has no unregistered documents",
				not unregistered,
				", ".join(unregistered[:5]) or "none",
			),
		)
	return checks


# ---------------------------------------------------------------- screens
def check_coverage(ctx) -> Check:
	empty = []
	sales_states = {(step.builder, bool(step.params.get("draft"))) for step in (ctx.plan or ()) if step.doctype == "Sales Invoice"}
	planned_optional = {
		("is_return", 1): ("sales_return", False),
		("docstatus", 0): ("counter_sales_invoice", True),
		("docstatus", 2): ("cancel", False),
	}
	for doctype, conditions in COVERAGE.items():
		for field, value in conditions:
			optional = planned_optional.get((field, value)) if doctype == "Sales Invoice" else None
			if optional and ctx.plan is not None and optional not in sales_states:
				continue
			if not frappe.db.exists(doctype, {"company": ctx.company, field: value}):
				empty.append(f"{doctype} {field}={value}")
	return Check("list views have data in every main state", not empty, ", ".join(empty) or "all present")


def check_reports(ctx) -> Check:
	from erpnext.accounts.report.gross_profit.gross_profit import execute as gross_profit
	from erpnext.stock.report.stock_balance.stock_balance import execute as stock_balance

	period = frappe._dict(company=ctx.company, from_date=ctx.start, to_date=ctx.end)
	results = {
		"Stock Balance": len(stock_balance(frappe._dict(period))[1]),
		"Gross Profit": len(gross_profit(frappe._dict(period, group_by="Invoice"))[1]),
	}
	if frappe.db.count("Project", {"company": ctx.company}):
		from erpnext.projects.report.project_summary.project_summary import execute as project_summary

		results["Project Summary"] = len(project_summary(frappe._dict(company=ctx.company))[1])
	if frappe.db.count("Timesheet", {"company": ctx.company, "docstatus": 1}):
		from erpnext.projects.report.timesheet_billing_summary.timesheet_billing_summary import (
			execute as timesheet_billing,
		)

		results["Timesheet Billing Summary"] = len(
			timesheet_billing(frappe._dict(company=ctx.company, from_date=ctx.start, to_date=ctx.end))[1]
		)
	empty = [name for name, n in results.items() if not n]
	return Check(
		"standard reports return rows", not empty, ", ".join(f"{k}: {v}" for k, v in results.items())
	)


def check_banking(ctx) -> list[Check]:
	"""Payments, bank reconciliation and weekly transfers.

	    modes           every mode the pack plans is used, through the demo's own accounts
	    clearance       matches a reconciliation done up to the end of the previous month
	    transfers       only the latest week's receipts remain in the collection account
	                    and the cash box
	"""
	from datetime import timedelta

	from erpnext.accounts.report.bank_reconciliation_statement.bank_reconciliation_statement import (
		execute as bank_reconciliation,
	)
	from erpnext.accounts.utils import get_balance_on

	from osduo_demo_gen.packs import load_pack
	from osduo_demo_gen.planner.transactions import planned_mode_names, reconciled_until

	banking = ctx.run.params.get("banking") or {}
	accounts = banking.get("accounts")
	if not accounts:
		return []  # runs from before the two-bank setup
	payments = frappe.db.sql(
		"""select pe.name, pe.payment_type, pe.mode_of_payment, pe.bank_account, pe.paid_from,
			pe.paid_to, pe.reference_no, pe.posting_date, pe.clearance_date
		from `tabPayment Entry` pe join `tabDemo Data Record` r
			on r.ref_doctype = 'Payment Entry' and r.ref_name = pe.name and r.run = %s
		where pe.docstatus = 1""",
		ctx.run.name,
		as_dict=True,
	)
	from osduo_demo_gen.locales import get_locale

	pack = load_pack(ctx.run.params.pack)
	planned = (
		{step.params["mode"] for step in ctx.plan
		 if step.builder in ("receive_payment", "pay_supplier", "refund") and step.params.get("mode")}
		if ctx.plan is not None else planned_mode_names(pack["banking"], get_locale(pack).counter_modes)
	)
	parties = [p for p in payments if p.payment_type != "Internal Transfer"]
	used = {p.mode_of_payment for p in parties}
	modes = Check(
		"payments use every planned mode",
		planned <= used,
		", ".join(f"{m}: {sum(p.mode_of_payment == m for p in parties)}" for m in sorted(used))
		+ (f"; never used: {', '.join(sorted(planned - used))}" if planned - used else ""),
	)

	ours = {a["bank_account"]: a["ledger"] for a in accounts.values()}
	reconciled = reconciled_until(to_date(ctx.end))
	bank = [p for p in parties if p.mode_of_payment != "Cash"]
	wrong = [
		p.name
		for p in bank
		if p.bank_account not in ours
		or ours[p.bank_account] not in (p.paid_from, p.paid_to)
		or not p.reference_no
		or (p.clearance_date and not (p.posting_date <= p.clearance_date <= reconciled))
		or (not p.clearance_date and p.posting_date < reconciled - timedelta(days=10))
	]
	cleared = sum(1 for p in bank if p.clearance_date)
	consistent = Check(
		"bank payments use the demo bank accounts and clear consistently",
		bool(not wrong and cleared and cleared < len(bank)),
		", ".join(wrong[:5]) or f"{cleared} cleared, {len(bank) - cleared} not yet (reconciled up to {reconciled})",
	)

	# weekly transfers: what is left is only what came in since the last one
	transfers = [p for p in payments if p.payment_type == "Internal Transfer"]
	cash = frappe.get_cached_value("Company", ctx.company, "default_cash_account")
	left = []
	planned_sweeps = {step.params.get("source") for step in (ctx.plan or ()) if step.builder == "bank_transfer"}
	for label, ledger in (("collection", accounts["collection"]["ledger"]), ("cash", cash)):
		if ctx.plan is not None and label not in planned_sweeps:
			continue
		last = max((p.posting_date for p in transfers if p.paid_from == ledger), default=None)
		balance = get_balance_on(account=ledger, date=ctx.end, company=ctx.company)
		since = frappe.db.sql(
			"""select coalesce(sum(debit - credit), 0) from `tabGL Entry`
			where account = %s and is_cancelled = 0 and posting_date >= %s and posting_date <= %s
			and not (voucher_type = 'Payment Entry' and voucher_no in %s)""",
			(ledger, last or ctx.start, ctx.end, tuple(p.name for p in transfers) or ("",)),
		)[0][0]
		if not last or abs(balance - since) > 1:
			left.append(f"{label}: balance {balance:,.2f}, received since last transfer {since:,.2f}")
	swept = Check(
		"collection account and cash moved to the main account weekly",
		not left,
		"; ".join(left) or f"{len(transfers)} transfers",
	)

	rows = {
		role: len(bank_reconciliation(frappe._dict(company=ctx.company, account=a["ledger"], report_date=ctx.end))[1])
		for role, a in accounts.items()
	}
	report = Check(
		"bank reconciliation statements have rows",
		all(rows.values()),
		", ".join(f"{role}: {n} rows" for role, n in rows.items()),
	)
	return [modes, consistent, *([swept] if planned_sweeps or ctx.plan is None else []), report]


def check_supplies(ctx) -> list[Check]:
	"""Own-use supplies: issues are expensed, and low stock has an open request.

	Every stocked supply at or below its reorder level has a purchase request or order
	still open. Only for runs that planned supplies.
	"""
	items = frappe.db.sql_list(
		"""select ref_name from `tabDemo Data Record`
		where run = %s and ref_doctype = 'Item' and plan_key like 'M:supply:item:%%'""",
		ctx.run.name,
	)
	if not items:
		return []
	issues = frappe.db.sql(
		"""select d.item_code, d.expense_account, a.root_type, se.posting_date
		from `tabStock Entry` se join `tabStock Entry Detail` d on d.parent = se.name
		left join `tabAccount` a on a.name = d.expense_account
		where se.company = %s and se.docstatus = 1 and se.stock_entry_type = 'Material Issue'""",
		ctx.company,
		as_dict=True,
	)
	not_expensed = sorted({i.item_code for i in issues if i.root_type != "Expense"})
	expensed = Check(
		"supply issues are expensed",
		bool(issues) and not not_expensed,
		f"{len(issues)} issue lines" + (f"; not to an expense account: {not_expensed}" if not_expensed else ""),
	)
	last_issue = {}
	for i in issues:
		last_issue[i.item_code] = max(last_issue.get(i.item_code, i.posting_date), i.posting_date)
	low = frappe.db.sql(
		"""select r.parent item, r.warehouse_reorder_level level, ifnull(b.actual_qty, 0) qty
		from `tabItem Reorder` r left join `tabBin` b on b.item_code = r.parent and b.warehouse = r.warehouse
		where r.parent in %(items)s and ifnull(b.actual_qty, 0) <= r.warehouse_reorder_level""",
		{"items": items},
		as_dict=True,
	)
	unordered = []
	for row in low:
		if last_issue.get(row.item) and to_date(last_issue[row.item]) >= to_date(ctx.end):
			continue  # dropped on the last day; the reorder would come tomorrow
		pending = frappe.db.sql(
			"""select 1 from `tabMaterial Request Item` i join `tabMaterial Request` m on m.name = i.parent
			where i.item_code = %(item)s and m.docstatus = 1 and m.material_request_type = 'Purchase'
				and ifnull(i.received_qty, 0) < i.qty
			union all
			select 1 from `tabPurchase Order Item` i join `tabPurchase Order` o on o.name = i.parent
			where i.item_code = %(item)s and o.docstatus = 1 and ifnull(i.received_qty, 0) < i.qty""",
			{"item": row.item},
		)
		if not pending:
			unordered.append(f"{row.item} ({row.qty:g} <= {row.level:g})")
	reorder = Check(
		"supplies at their reorder level are on order",
		not unordered,
		f"{len(low)} at or below the level" + (f"; not on order: {unordered}" if unordered else ""),
	)
	return [expensed, reorder]
