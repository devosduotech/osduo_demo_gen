"""Native ERPNext POS documents and the checked closing-session mapping."""

import frappe
from erpnext.accounts.doctype.pos_closing_entry.pos_closing_entry import make_closing_entry_from_opening
from erpnext.accounts.doctype.pos_invoice.pos_invoice import make_sales_return

from osduo_demo_gen.writers.builders import _credit_terms, _dated, _price_list, _save, insert

MODES = ("Cash", "Credit Card")


def pos_pricing_rule(p, w, pd):
	company = frappe.get_cached_doc("Company", w.company)
	return insert(frappe.get_doc({
		"doctype": "Pricing Rule", "title": f"{w.abbr} POS promotion for {p.item}",
		"apply_on": "Item Code", "price_or_product_discount": "Price",
		"selling": 1, "company": w.company, "currency": company.default_currency,
		"items": [{"item_code": p.item}], "rate_or_discount": "Discount Percentage",
		"discount_percentage": 10, "valid_from": p.start, "valid_upto": p.end,
	}))


def pos_profile(p, w, pd):
	company = frappe.get_cached_doc("Company", w.company)
	return insert(frappe.get_doc({
		"doctype": "POS Profile", "name": f"{w.abbr} Demo {p.outlet}", "company": w.company,
		"customer": p.customer, "warehouse": f"{p.outlet} - {w.abbr}",
		"selling_price_list": w.selling_price_list, "currency": company.default_currency,
		"write_off_account": company.round_off_account or company.default_expense_account,
		"cost_center": company.cost_center, "write_off_cost_center": company.cost_center,
		"account_for_change_amount": w.cash_account, "update_stock": 1,
		"applicable_for_users": [{"user": frappe.session.user}],
		"payments": [{"mode_of_payment": mode, "default": index == 0}
			for index, mode in enumerate(p.get("modes", MODES))],
	}))


def pos_opening(p, w, pd):
	return _save(frappe.get_doc({
		"doctype": "POS Opening Entry", "period_start_date": f"{pd.posting_date} {pd.posting_time}",
		"company": w.company, "pos_profile": p.profile, "user": frappe.session.user,
		"balance_details": [{"mode_of_payment": mode, "opening_amount": 0} for mode in p.get("modes", MODES)],
	}), pd)


def pos_invoice(p, w, pd):
	warehouse = f"{p.outlet} - {w.abbr}"
	doc = frappe.get_doc({
		"doctype": "POS Invoice", "is_pos": 1, "update_stock": 1,
		"company": w.company, "pos_profile": p.profile, "customer": p.customer, "set_warehouse": warehouse,
		"items": [{"item_code": p.item, "qty": p.qty, "rate": p.rate, "warehouse": warehouse}],
		"payments": [{"mode_of_payment": p.mode, "amount": 0, "default": 1}],
	})
	_dated(doc, pd)
	_price_list(doc, w)
	_credit_terms(doc, 0)
	w.locale.sales_taxes(doc, w)
	_save(doc, pd, submit=False, fill_taxes=True, tax_inclusive=w.locale.prices_include_tax)
	doc.payments[0].amount = doc.rounded_total or doc.grand_total
	doc.submit()
	return doc


def pos_closing(p, w, pd):
	doc = make_closing_entry_from_opening(frappe.get_doc("POS Opening Entry", p.opening))
	if set(p.invoices) != {row.pos_invoice for row in doc.pos_invoices}:
		frappe.throw("POS session differs from the registered demo invoices; refusing consolidation.")
	doc.period_end_date = f"{pd.posting_date} {pd.posting_time}"
	for row in doc.payment_reconciliation:
		row.closing_amount = row.expected_amount
	return _save(doc, pd, submit=False)


def pos_return(p, w, pd):
	doc = make_sales_return(p.original)
	_dated(doc, pd)
	_credit_terms(doc, 0)
	_save(doc, pd, submit=False)
	doc.payments[0].amount = doc.rounded_total or doc.grand_total
	for row in doc.payments[1:]:
		row.amount = 0
	doc.submit()
	return doc


def pos_consolidate(p, w, pd):
	doc = frappe.get_doc("POS Closing Entry", p.closing)
	if doc.docstatus != 1:
		doc.flags.ignore_permissions = True
		doc.submit()
	elif doc.status != "Submitted":
		doc.retry()
	doc.reload()
	if doc.docstatus != 1 or doc.status != "Submitted":
		frappe.throw(f"POS session {doc.name} did not consolidate.")
	return doc


def consolidation_documents(closing_name):
	"""Collect core-created vouchers inside the closing transaction, before its commit."""
	closing = frappe.get_doc("POS Closing Entry", closing_name)
	if closing.docstatus != 1 or closing.status != "Submitted":
		return set()
	logs = frappe.get_all("POS Invoice Merge Log", filters={"pos_closing_entry": closing_name}, pluck="name")
	return {("POS Invoice Merge Log", name) for name in logs} | {
		("Sales Invoice", name)
		for row in closing.pos_invoices
		if (name := frappe.db.get_value("POS Invoice", row.pos_invoice, "consolidated_invoice"))
	}
