"""Create demo stays and let Kamra price, post, and settle their folios."""

from datetime import timedelta

import frappe

from osduo_demo_gen.dates import to_date
from osduo_demo_gen.writers.builders import insert


def kamra_insert(p, wctx, pd):
	return insert(frappe.get_doc({"doctype": pd.doctype, **p}))


def kamra_property(p, wctx, pd):
	# Kamra aligns the site's timezone to its sole property's timezone.
	# Give the demo property the existing site timezone to avoid changing it.
	p.timezone = frappe.db.get_single_value("System Settings", "time_zone") or ""
	return kamra_insert(p, wctx, pd)


def kamra_reservation(p, wctx, pd):
	doc = frappe.get_doc({"doctype": "Reservation", **p})
	doc.flags.allow_past_check_in = True
	if p.status in ("Checked In", "Checked Out"):
		doc.actual_check_in = f"{p.check_in_date} 14:00:00"
	if p.status == "Checked Out":
		doc.actual_check_out = f"{p.check_out_date} 11:00:00"
		doc.check_out_business_date = p.check_out_date
	insert(doc)
	if p.status == "Checked In":
		room = frappe.get_doc("Room", p.room)
		room.occupancy_status = "Occupied"
		room.flags.notify_update = False
		room.save(ignore_permissions=True)
	return doc


def kamra_folio(p, wctx, pd):
	from kamra.api import add_folio_payment
	from kamra.folio import close_folio, open_folio, post_room_night, save_folios

	stay = frappe.get_doc("Reservation", p.reservation)
	existing = frappe.db.exists("Folio", {"reservation": stay.name, "folio_type": "Guest"})
	if existing and not frappe.db.exists(
		"Demo Data Record",
		{
			"run": wctx.run_name,
			"ref_doctype": "Folio",
			"ref_name": existing,
			"state": "Created",
		},
	):
		frappe.throw(f"Folio {existing} already exists outside this demo run.")
	name = open_folio(stay)
	closed = stay.status == "Checked Out"
	cutoff = to_date(stay.check_out_date if closed else p.business_date)
	night = to_date(stay.check_in_date)
	folios = {}
	while night < cutoff:
		post_room_night(stay, night, folios)
		night += timedelta(days=1)
	save_folios(folios)
	if closed:
		balance = frappe.db.get_value("Folio", name, "balance")
		if balance > 0:
			add_folio_payment(name, mode=p.mode, amount=balance, idempotency_key=f"demogen:{pd.key}")
		close_folio(name)
	doc = frappe.get_doc("Folio", name)
	posted_rows = {
		(row.source_doctype, row.source_name)
		for row in frappe.get_all(
			"Folio Ledger Entry", filters={"folio": name}, fields=["source_doctype", "source_name"]
		)
	}
	if not doc.charges or any(
		(row.doctype, row.name) not in posted_rows for row in [*doc.charges, *doc.payments]
	):
		frappe.throw(f"Kamra did not post all folio lines to the ledger for {name}.")
	# Some Kamra versions open folios in the reservation controller.
	# Keep ownership with the step that originally created the folio.
	doc.flags.demo_reused = bool(existing)
	return doc
