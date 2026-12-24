"""Backed-up demo-run cleanup for designated disposable test sites.

This never restores arbitrary SQL and never deletes a company shell. It removes
all registry-owned demo runs through the normal backed-up uninstall path and
then verifies that the demo companies have no remaining ledger rows.
"""

import frappe

from osduo_demo_gen.coordinator import DemoDataError, mutation
from osduo_demo_gen.registry import DONE_STATES
from osduo_demo_gen.service import uninstall
from osduo_demo_gen.setup.company import DEMO_LABEL


def dispose_site(confirm_site: str, log=print):
	return mutation(_dispose_site)(confirm_site, log)


def _residual_check(companies, active_runs=()):
	if not companies:
		return
	residual = []
	for ledger in ("GL Entry", "Stock Ledger Entry", "Payment Ledger Entry"):
		if active_runs:
			count = frappe.db.sql(
				f"""select count(*) from `tab{ledger}` l
				where l.company in %(companies)s and not exists (
					select 1 from `tabDemo Data Record` r
					join `tabDemo Data Run` d on d.name = r.run and d.company = l.company
					where r.run in %(runs)s and r.state in %(states)s
					and r.ref_doctype = l.voucher_type and r.ref_name = l.voucher_no
				)""",
				{"companies": companies, "runs": active_runs, "states": (*DONE_STATES, "Cancelled")},
			)[0][0]
		else:
			count = frappe.db.count(ledger, {"company": ["in", companies]})
		if count:
			residual.append(f"{ledger}: {count}")
	if residual:
		raise DemoDataError(
			"Disposal refused; manual transactions remain in demo companies ("
			+ ", ".join(residual) + "). Delete them explicitly and retry."
		)


def _dispose_site(confirm_site: str, log):
	site = frappe.local.site
	if frappe.conf.get("osduo_demo_gen_disposable_site") not in (1, "1"):
		raise DemoDataError(
			"This site is not designated as disposable. Set osduo_demo_gen_disposable_site=1 "
			"only on a dedicated, egress-isolated test site."
		)
	if confirm_site != site:
		raise DemoDataError(f"Confirmation must repeat the site name {site!r} exactly.")
	from osduo_demo_gen import jobs

	if jobs.job_active():
		raise DemoDataError("A Desk job is active; wait for it to finish before site disposal.")
	companies = sorted({
		*frappe.get_all("Company", filters={"company_description": DEMO_LABEL}, pluck="name"),
		*(company for company in frappe.get_all("Demo Data Run",
			filters={"status": ["!=", "Uninstalled"]}, pluck="company") if company),
	})
	runs = frappe.get_all("Demo Data Run", filters={"status": ["!=", "Uninstalled"]}, pluck="name")
	_residual_check(companies, runs)
	for name in runs:
		log(f"Removing {name} using the registry-only cleanup")
		uninstall(name, log=log, confirmed=True)
	_residual_check(companies)
	frappe.db.commit()
	result = {
		"site": site,
		"runs_removed": len(runs),
		"retained_company_shells": companies,
		"residual_ledger_rows": {},
	}
	log(f"Disposal ledger checks passed on {site}: {len(runs)} runs removed, {len(companies)} company shells retained.")
	return result
