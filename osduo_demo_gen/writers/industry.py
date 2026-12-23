"""ERPNext document adapters for industry scenarios."""

import frappe

from osduo_demo_gen.compat import mapper
from osduo_demo_gen.writers.builders import _credit_terms, _dated, _save, insert, reused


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


def demo_project(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Project", "company": w.company, "customer": p.customer,
		"project_name": f"{w.company} — {p.title} {p.number:02}",
		"expected_start_date": p.start, "expected_end_date": p.end,
		"percent_complete_method": "Task Completion",
	}))


def demo_task(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Task", "project": p.project, "subject": p.title,
		"exp_start_date": p.start, "exp_end_date": p.end, "status": p.status,
		"depends_on": [{"task": p.previous}] if p.previous else [],
	}))


def demo_bom(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "BOM", "item": p.item, "company": w.company, "quantity": 1,
		"is_active": 1, "is_default": 1,
		"items": [{"item_code": row["item"], "qty": row["qty"]} for row in p.materials],
	}), pd)


def demo_work_order(p, w, pd):
	doc = frappe.get_doc({
		"doctype": "Work Order", "company": w.company, "production_item": p.item,
		"bom_no": p.bom, "qty": p.qty, "planned_start_date": f"{pd.posting_date} {pd.posting_time}",
		"source_warehouse": f"{p.source} - {w.abbr}", "wip_warehouse": f"{p.wip} - {w.abbr}",
		"fg_warehouse": f"{p.finished} - {w.abbr}", "skip_transfer": not p.transfer,
	})
	doc.set_required_items()
	return _save(doc, pd)


def demo_batch(p, w, pd):
	return insert(frappe.get_doc({
		"doctype": "Batch", "batch_id": f"{p.item}-DG-{p.number:03}",
		"item": p.item, "manufacturing_date": pd.posting_date, "expiry_date": p.expiry,
	}))


def demo_manufacture(p, w, pd):
	make_stock_entry = mapper("erpnext.manufacturing.doctype.work_order.work_order", "make_stock_entry")
	doc = frappe.get_doc(make_stock_entry(p.order, p.purpose, p.qty))
	if p.get("batch"):
		for row in doc.items:
			if row.is_finished_item:
				row.use_serial_batch_fields = 1
				row.batch_no = p.batch
	return _save(doc, pd)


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
	return _save(frappe.get_doc({
		"doctype": "Quality Inspection", "inspection_type": "In Process",
		"reference_type": "Stock Entry", "reference_name": p.receipt, "item_code": p.item,
		"batch_no": p.batch, "quality_inspection_template": p.template,
		"report_date": pd.posting_date, "inspected_by": frappe.session.user, "sample_size": 1,
		"readings": [{"specification": p.parameter, "reading_1": "10" if p.accepted else "16"}],
	}), pd)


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
			"project": p.project}],
	}), pd)


def demo_service_invoice(p, w, pd):
	make_invoice = mapper("erpnext.selling.doctype.sales_order.sales_order", "make_sales_invoice")
	doc = make_invoice(p.order)
	doc.project = p.project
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
