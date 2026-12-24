"""ERPNext document adapters for industry scenarios."""

from datetime import datetime, time, timedelta

import frappe

from osduo_demo_gen.compat import mapper
from osduo_demo_gen.writers.builders import _credit_terms, _dated, _lines, _price_list, _save, insert, reused


def demo_lead(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Lead", "first_name": p.name, "company_name": p.company_name,
		"status": "Lead", "type": "Client",
	}))


def demo_opportunity(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Opportunity", "opportunity_from": p.party_type, "party_name": p.party,
		"company": w.company, "title": p.title, "status": p.status,
	})
	return _save(doc, pd, submit=False)


def demo_sales_activity(p, w, pd):
	start = datetime.combine(pd.posting_date, time(11))
	return insert(frappe.get_doc({
		"doctype": "Event", "subject": p.subject, "event_type": "Private", "starts_on": start,
		"ends_on": start + timedelta(minutes=30), "send_reminder": 0, "sync_with_google_calendar": 0,
		"event_participants": [{"reference_doctype": "Lead", "reference_docname": p.lead}],
	}))


def demo_project_cost_center(p, w, pd):
	default_center = frappe.db.get_value("Company", w.company, "cost_center")
	parent = frappe.db.get_value("Cost Center", default_center, "parent_cost_center")
	return insert(frappe.get_doc({
		"doctype": "Cost Center", "cost_center_name": p.label, "company": w.company,
		"parent_cost_center": parent,
	}))


def demo_project(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Project", "company": w.company, "customer": p.customer,
		"project_name": f"{w.company} — {p.title} {p.number:02}",
		"expected_start_date": p.start, "expected_end_date": p.end,
		"cost_center": p.cost_center,
		"percent_complete_method": "Task Completion", "project_template": p.template,
	}))


def demo_task(p, w, pd):
	name = frappe.db.get_value("Task", {"project": p.project, "template_task": p.template_task})
	if not name:
		frappe.throw(f"Project {p.project} did not create a task from the template.")
	doc = frappe.get_doc("Task", name)
	doc.status = p.status
	doc.save(ignore_permissions=True)
	return doc


def demo_template_task(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Task", "subject": p.title, "is_template": 1, "status": "Template",
		"start": p.start, "duration": p.duration, "is_milestone": p.milestone,
		"depends_on": [{"task": p.previous}] if p.previous else [],
	}))


def demo_project_template(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Project Template", "name": f"{w.abbr} {p.title}",
		"tasks": [{"task": name} for name in p.tasks],
	}))


def demo_timesheet(p, w, pd):
	start = datetime.combine(pd.posting_date, time(10))
	return _save(frappe.get_doc({
		"doctype": "Timesheet", "company": w.company, "parent_project": p.project,
		"time_logs": [{"project": p.project, "task": p.task, "from_time": start,
			"to_time": start + timedelta(hours=p.hours), "hours": p.hours, "costing_rate": p.rate}],
	}), pd)


def demo_bom(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "BOM", "item": p.item, "company": w.company,
		"quantity": 10 if p.get("process_loss") else 1,
		"is_active": 1, "is_default": 1,
		"routing": p.get("routing"), "with_operations": bool(p.get("routing")),
		"transfer_material_against": "Work Order" if p.get("routing") else None,
		"process_loss_percentage": p.get("process_loss", 0),
		"items": [{"item_code": row["item"], "qty": row["qty"], "bom_no": row.get("bom")} for row in p.materials],
		"secondary_items": [{"item_code": p.scrap, "qty": 1, "secondary_item_type": "Scrap",
			"valuation_type": "Valuation Rate"}] if p.get("scrap") else [],
	}), pd)


def demo_work_order(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Work Order", "company": w.company, "production_item": p.item,
		"bom_no": p.bom, "qty": p.qty, "planned_start_date": f"{pd.posting_date} {pd.posting_time}",
		"source_warehouse": f"{p.source} - {w.abbr}", "wip_warehouse": f"{p.wip} - {w.abbr}",
		"fg_warehouse": f"{p.finished} - {w.abbr}", "skip_transfer": not p.transfer,
		"use_multi_level_bom": 0,
	})
	if p.get("scrap_warehouse"):
		doc.scrap_warehouse = f"{p.scrap_warehouse} - {w.abbr}"
	if p.get("production_plan"):
		doc.production_plan = p.production_plan
		doc.production_plan_item = frappe.db.get_value(
			"Production Plan Item", {"parent": p.production_plan, "item_code": p.item},
		)
	doc.set_work_order_operations()
	doc.set_required_items()
	return _save(doc, pd)


def demo_production_plan(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Production Plan", "company": w.company,
		"po_items": [{
			"item_code": row["item"], "bom_no": row["bom"], "planned_qty": row["qty"],
			"planned_start_date": pd.posting_date, "stock_uom": "Nos",
			"warehouse": f"{row['warehouse']} - {w.abbr}",
		} for row in p["items"]],
	}), pd)


def demo_workstation(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Workstation", "workstation_name": f"{w.abbr} {p.label}",
		"working_hours": [{"start_time": "08:00:00", "end_time": "18:00:00"}],
	}))


def demo_operation(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Operation", "name": f"{w.abbr} {p.label}", "workstation": p.workstation,
	}))


def demo_routing(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Routing", "routing_name": f"{w.abbr} {p.label}",
		"operations": [{
			"operation": row["operation"], "workstation": row["workstation"],
			"time_in_mins": row["minutes"], "hour_rate": 480,
		} for row in p.operations],
	}))


def demo_complete_job_card(p, w, pd):
	name = frappe.db.get_value("Job Card", {"work_order": p.order, "operation": p.operation, "docstatus": ["<", 2]})
	if not name:
		frappe.throw(f"No automatically generated Job Card for {p.order}/{p.operation}")
	doc = frappe.get_doc("Job Card", name)
	if doc.docstatus == 1:
		return doc
	start = datetime.combine(pd.posting_date, time(9)) + timedelta(minutes=p.offset)
	doc.posting_date = pd.posting_date
	doc.append("time_logs", {"from_time": start, "to_time": start + timedelta(minutes=p.minutes), "completed_qty": p.qty})
	doc.flags.ignore_permissions = True
	doc.submit()
	return doc


def demo_batch(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Batch", "batch_id": f"{p.item}-DG-{p.number:03}",
		"item": p.item, "manufacturing_date": pd.posting_date, "expiry_date": p.expiry,
	}))


def _fefo_batch(item, warehouse, pd, required):
	"""Use ERPNext's historical bundle and stock-ledger availability."""
	from erpnext.stock.doctype.batch.batch import get_batch_qty

	available = get_batch_qty(item_code=item, warehouse=warehouse,
		posting_date=pd.posting_date, posting_time=pd.posting_time, for_stock_levels=True)
	rejected = set(frappe.get_all("Quality Inspection", filters={
		"item_code": item, "docstatus": 1, "status": "Rejected", "report_date": ["<=", pd.posting_date],
	}, pluck="batch_no"))
	for row in sorted(available, key=lambda batch: (batch.expiry_date is None, batch.expiry_date, batch.batch_no)):
		if row.batch_no in rejected or (row.expiry_date and row.expiry_date < pd.posting_date):
			continue
		if row.qty >= required:
			return row.batch_no
	frappe.throw(f"No eligible batch has {required} units of {item} in {warehouse} on {pd.posting_date}.")


def demo_manufacture(p, w, pd):
	make_stock_entry = mapper("erpnext.manufacturing.doctype.work_order.work_order", "make_stock_entry")
	doc = frappe.get_doc(make_stock_entry(p.order, p.purpose, p.qty))
	if p.get("raw_batches"):
		batch_items = {row["item"] for row in p.raw_batches}
		for row in doc.items:
			if row.s_warehouse and row.item_code in batch_items:
				row.use_serial_batch_fields = 1
				row.batch_no = _fefo_batch(row.item_code, row.s_warehouse, pd, row.qty)
	if p.get("batch"):
		for row in doc.items:
			if row.is_finished_item:
				row.use_serial_batch_fields = 1
				row.batch_no = p.batch
	return _save(doc, pd)


def demo_batch_sale(p, w, pd):
	warehouse = f"{p.warehouse} - {w.abbr}"
	batch = _fefo_batch(p.item, warehouse, pd, 1)
	doc = frappe.get_doc({
		"doctype": "Sales Invoice", "company": w.company, "customer": p.customer,
		"update_stock": 1, "set_warehouse": warehouse,
		"items": [{"item_code": p.item, "qty": 1, "rate": p.rate, "warehouse": warehouse,
			"batch_no": batch, "use_serial_batch_fields": 1}],
	})
	_dated(doc, pd)
	_price_list(doc, w)
	_credit_terms(doc, 30)
	w.locale.sales_taxes(doc, w)
	return _save(doc, pd, fill_taxes=True)


def demo_quality_template(p, w, pd):
	name = f"{w.abbr} Demo {p.label}"
	if frappe.db.exists("Quality Inspection Template", name):
		return reused("Quality Inspection Template", name)
	return insert(frappe.get_doc({
		"doctype": "Quality Inspection Template", "quality_inspection_template_name": name,
		"item_quality_inspection_parameter": [{"specification": p.parameter, "numeric": 1, "min_value": 8, "max_value": 12}],
	}))


def demo_quality_parameter(p, w, pd):
	name = f"{w.abbr} Demo {p.label}"
	if frappe.db.exists("Quality Inspection Parameter", name):
		return reused("Quality Inspection Parameter", name)
	return insert(frappe.get_doc({"doctype": "Quality Inspection Parameter", "parameter": name}))


def demo_quality(p, w, pd):
	batch = p.batch
	if p.get("reference") == "Sales Invoice":
		line = frappe.get_doc("Sales Invoice", p.receipt).items[0]
		batch = line.batch_no
	doc = frappe.get_doc({
		"doctype": "Quality Inspection", "inspection_type": p.get("type", "In Process"),
		"reference_type": p.get("reference", "Stock Entry"), "reference_name": p.receipt, "item_code": p.item,
		"batch_no": batch, "quality_inspection_template": p.template,
		"report_date": pd.posting_date, "inspected_by": frappe.session.user, "sample_size": 1,
	})
	doc.get_item_specification_details()
	for reading in doc.readings:
		reading.reading_1 = "10" if p.accepted else "16"
	return _save(doc, pd)


def demo_outlet_transfer(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Stock Entry", "stock_entry_type": "Material Transfer", "company": w.company,
		"items": [{"item_code": p.item, "qty": p.qty, "s_warehouse": w.default_warehouse,
			"t_warehouse": f"{p.destination} - {w.abbr}"}],
	}), pd)


def demo_project_issue(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "company": w.company,
		"project": p.project,
		"items": [{"item_code": p.item, "qty": p.qty, "s_warehouse": f"{p.warehouse} - {w.abbr}",
			"project": p.project, "cost_center": frappe.db.get_value("Project", p.project, "cost_center")}],
	}), pd)


def demo_subcontract_warehouse(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Warehouse", "warehouse_name": f"{w.abbr} {p.label}", "company": w.company,
	}))


def demo_subcontract_po(p, w, pd):
	warehouse = f"{p.warehouse} - {w.abbr}"
	uom = frappe.db.get_value("Item", p.item, "stock_uom")
	doc = frappe.get_doc({
		"doctype": "Purchase Order", "company": w.company, "supplier": p.supplier,
		"is_subcontracted": 1, "set_warehouse": warehouse, "supplier_warehouse": p.supplier_warehouse,
		"schedule_date": p.schedule_date,
		"items": [{"item_code": p.item, "qty": p.qty, "rate": p.rate, "bom": p.bom,
			"fg_item": p.finished_item, "fg_item_qty": p.qty,
			"uom": uom, "stock_uom": uom, "conversion_factor": 1,
			"warehouse": warehouse, "schedule_date": p.schedule_date}],
	})
	_price_list(doc, w)
	w.locale.purchase_taxes(doc, w)
	return _save(doc, pd, fill_taxes=True)


def demo_subcontract_order(p, w, pd):
	make_order = mapper("erpnext.buying.doctype.purchase_order.purchase_order", "make_subcontracting_order")
	target = frappe.new_doc("Subcontracting Order")
	_dated(target, pd)
	doc = make_order(p.purchase_order, target_doc=target)
	return _save(doc, pd)


def demo_subcontract_send(p, w, pd):
	from erpnext.controllers.subcontracting_controller import make_rm_stock_entry

	return _save(frappe.get_doc(make_rm_stock_entry(p.order)), pd)


def demo_subcontract_receipt(p, w, pd):
	make_receipt = mapper("erpnext.subcontracting.doctype.subcontracting_order.subcontracting_order",
		"make_subcontracting_receipt")
	doc = make_receipt(p.order)
	doc.set_warehouse = f"{p.warehouse} - {w.abbr}"
	for row in doc.items:
		row.warehouse = doc.set_warehouse
	return _save(doc, pd)


def demo_project_expense(p, w, pd):
	expense = frappe.db.get_value("Company", w.company, "default_expense_account")
	center = frappe.db.get_value("Project", p.project, "cost_center")
	return _save(frappe.get_doc({
		"doctype": "Journal Entry", "company": w.company, "voucher_type": "Journal Entry",
		"user_remark": f"Fictional site supervision expense for {p.project}.",
		"accounts": [
			{"account": expense, "debit_in_account_currency": p.amount,
				"cost_center": center,
				"project": p.project},
			{"account": w.cash_account, "credit_in_account_currency": p.amount,
				"cost_center": center},
		],
	}), pd)


def demo_rfq(p, w, pd):
	lines = _lines(p.lines, w, "schedule_date", pd.posting_date + timedelta(days=5))
	for row in lines:
		uom = frappe.db.get_value("Item", row["item_code"], "stock_uom")
		row.update(uom=uom, stock_uom=uom, conversion_factor=1)
	return _save(frappe.get_doc({
		"doctype": "Request for Quotation", "company": w.company,
		"subject": "Demo supply bid", "message_for_supplier": "Fictional RFQ for evaluation only.",
		"suppliers": [{"supplier": name, "send_email": 0} for name in p.suppliers],
		"items": lines,
	}), pd)


def demo_supplier_quote(p, w, pd):
	make_quote = mapper("erpnext.buying.doctype.request_for_quotation.request_for_quotation", "make_supplier_quotation_from_rfq")
	doc = make_quote(p.rfq, for_supplier=p.supplier)
	_price_list(doc, w)
	for row in doc.items:
		row.rate = p.rate
		row.price_list_rate = p.rate
	return _save(doc, pd)


def demo_award_bid(p, w, pd):
	make_order = mapper("erpnext.buying.doctype.supplier_quotation.supplier_quotation", "make_purchase_order")
	doc = make_order(p.supplier_quotation)
	required = pd.posting_date + timedelta(days=5)
	if not doc.get("schedule_date"):
		doc.schedule_date = required
	for row in doc.items:
		if not row.get("schedule_date"):
			row.schedule_date = required
	return _save(doc, pd)


def demo_purchase_return(p, w, pd):
	make_return = mapper("erpnext.stock.doctype.purchase_receipt.purchase_receipt", "make_purchase_return")
	doc = make_return(p.against)
	doc.items[0].qty = -1
	return _save(doc, pd)


def demo_service_invoice(p, w, pd):
	make_invoice = mapper("erpnext.selling.doctype.sales_order.sales_order", "make_sales_invoice")
	doc = make_invoice(p.order)
	doc.project = p.project
	if p.get("subcontract_bill"):
		doc.remarks = f"Milestone billed after subcontractor invoice {p.subcontract_bill}."
	if p.project:
		doc.cost_center = frappe.db.get_value("Project", p.project, "cost_center")
		for row in doc.items:
			row.project = p.project
			row.cost_center = doc.cost_center
	_dated(doc, pd)
	_credit_terms(doc, 30)
	w.locale.sales_taxes(doc, w)
	return _save(doc, pd, fill_taxes=True)


def demo_warranty(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Warranty Claim", "customer": p.customer, "company": w.company,
		"complaint_date": pd.posting_date, "status": "Open",
		"complaint": f"Fictional follow-up on {p.label}. Demo service invoice: {p.invoice}.",
	}))


def demo_asset_category(p, w, pd):
	accounts = {"company_name": w.company}
	for field, account_type in (
		("fixed_asset_account", "Fixed Asset"),
		("accumulated_depreciation_account", "Accumulated Depreciation"),
		("depreciation_expense_account", "Depreciation"),
	):
		account = frappe.db.get_value("Account", {"company": w.company, "account_type": account_type, "is_group": 0})
		if not account:
			frappe.throw(f"No {account_type} account in {w.company}.")
		accounts[field] = account
	return insert(frappe.get_doc({
		"doctype": "Asset Category", "asset_category_name": f"{w.abbr} Demo Workshop Equipment",
		"enable_cwip_accounting": 0, "accounts": [accounts],
	}))


def demo_asset_location(p, w, pd):
	return insert(frappe.get_doc({"doctype": "Location", "location_name": f"{w.abbr} Demo {p.label}"}))


def demo_asset_receipt(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Purchase Receipt", "supplier": p.supplier, "company": w.company,
		"items": [{"item_code": p.item, "qty": 1, "rate": p.rate, "asset_location": p.location}],
	})
	_price_list(doc, w)
	w.locale.purchase_taxes(doc, w)
	return _save(doc, pd, fill_taxes=True)


def demo_asset_capitalize(p, w, pd):
	name = frappe.db.get_value("Asset", {"purchase_receipt": p.receipt, "item_code": p.item})
	if not name:
		frappe.throw(f"No asset was created by {p.receipt}.")
	doc = frappe.get_doc("Asset", name)
	doc.available_for_use_date = pd.posting_date
	doc.calculate_depreciation = 1
	doc.set("finance_books", [{
		"depreciation_method": "Straight Line", "total_number_of_depreciations": 24,
		"frequency_of_depreciation": 1, "depreciation_start_date": p.first_depreciation,
	}])
	doc.flags.ignore_permissions = True
	doc.submit()
	return doc


def demo_asset_move(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Asset Movement", "company": w.company, "purpose": "Transfer",
		"transaction_date": f"{pd.posting_date} {pd.posting_time}",
		"assets": [{"asset": p.asset, "source_location": p.source, "target_location": p.target}],
	}), pd)


def demo_serial_no(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Serial No", "serial_no": p.number, "item_code": p.item, "company": w.company,
	}))


def demo_serial_receipt(p, w, pd):
	make_receipt = mapper("erpnext.buying.doctype.purchase_order.purchase_order", "make_purchase_receipt")
	doc = make_receipt(p.purchase_order)
	for row in doc.items:
		row.use_serial_batch_fields = 1
		row.serial_no = "\n".join(p.serials)
		row.warehouse = f"{p.warehouse} - {w.abbr}"
	return _save(doc, pd)


def demo_serial_transfer(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Stock Entry", "stock_entry_type": "Material Transfer", "company": w.company,
		"items": [{"item_code": p.item, "qty": 1, "serial_no": p.serial, "use_serial_batch_fields": 1,
			"s_warehouse": f"{p.source} - {w.abbr}", "t_warehouse": f"{p.target} - {w.abbr}"}],
	})
	return _save(doc, pd)


def demo_serial_sale(p, w, pd):
	warehouse = f"{p.warehouse} - {w.abbr}"
	doc = frappe.get_doc({
		"doctype": "Sales Invoice", "company": w.company, "customer": p.customer,
		"update_stock": 1, "set_warehouse": warehouse,
		"items": [{"item_code": p.item, "qty": 1, "rate": p.rate, "warehouse": warehouse,
			"serial_no": p.serial, "use_serial_batch_fields": 1}],
	})
	_dated(doc, pd)
	_price_list(doc, w)
	_credit_terms(doc, 30)
	w.locale.sales_taxes(doc, w)
	return _save(doc, pd, fill_taxes=True)


def demo_replenishment(p, w, pd):
	uom = frappe.db.get_value("Item", p.item, "stock_uom")
	return _save(frappe.get_doc({
		"doctype": "Material Request", "company": w.company,
		"material_request_type": "Purchase", "schedule_date": p.schedule_date,
		"items": [{"item_code": p.item, "qty": p.qty, "uom": uom, "stock_uom": uom,
			"conversion_factor": 1, "warehouse": f"{p.warehouse} - {w.abbr}", "rate": p.rate}],
	}), pd)


def demo_replenishment_order(p, w, pd):
	make_order = mapper("erpnext.stock.doctype.material_request.material_request", "make_purchase_order")
	doc = make_order(p.request, args={"supplier": p.supplier})
	required = frappe.db.get_value("Material Request", p.request, "schedule_date") or pd.posting_date + timedelta(days=5)
	if not doc.get("schedule_date"):
		doc.schedule_date = required
	for row in doc.items:
		if not row.get("schedule_date"):
			row.schedule_date = required
	return _save(doc, pd)


def demo_stock_reconciliation(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Stock Reconciliation", "company": w.company, "purpose": "Stock Reconciliation",
		"items": [{"item_code": p.item, "warehouse": f"{p.warehouse} - {w.abbr}",
			"qty": p.qty, "valuation_rate": p.rate}],
	}), pd)


def demo_sales_person(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Sales Person", "sales_person_name": p.name, "is_group": 0,
	}))


def demo_maintenance_schedule(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Maintenance Schedule", "company": w.company, "customer": p.customer,
		"transaction_date": pd.posting_date,
		"items": [{
			"item_code": p.item, "start_date": p.start, "end_date": p.end,
			"periodicity": "Monthly", "no_of_visits": 1, "sales_person": p.person,
		}],
	})
	_dated(doc, pd)
	doc.generate_schedule()
	if not doc.schedules:
		frappe.throw(f"No maintenance dates generated for {p.item}.")
	doc.flags.ignore_permissions = True
	doc.submit()
	return doc


def demo_maintenance_visit(p, w, pd):
	make_visit = mapper("erpnext.maintenance.doctype.maintenance_schedule.maintenance_schedule", "make_maintenance_visit")
	doc = make_visit(p.schedule)
	_dated(doc, pd)
	doc.completion_status = "Fully Completed"
	for row in doc.purposes:
		row.work_done = p.work
	return _save(doc, pd)


def demo_maintenance_issue(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "company": w.company,
		"expense_account": frappe.db.get_value("Company", w.company, "default_expense_account"),
		"cost_center": frappe.db.get_value("Company", w.company, "cost_center"),
		"remarks": f"Spare parts consumed during {p.visit}.",
		"items": [{"item_code": p.item, "qty": p.qty, "s_warehouse": f"{p.warehouse} - {w.abbr}"}],
	}), pd)


def demo_asset_depreciation(p, w, pd):
	from erpnext.assets.doctype.asset.depreciation import make_depreciation_entry

	name = frappe.db.get_value("Asset Depreciation Schedule", {"asset": p.asset, "docstatus": 1})
	if not name:
		frappe.throw(f"No submitted depreciation schedule for {p.asset}.")
	schedule = make_depreciation_entry(name, date=pd.posting_date, sch_start_idx=0, sch_end_idx=1)
	journal = schedule.depreciation_schedule[0].journal_entry
	if not journal:
		frappe.throw(f"The first depreciation for {p.asset} was not posted.")
	return frappe.get_doc("Journal Entry", journal)
