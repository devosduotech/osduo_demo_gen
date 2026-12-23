"""Serialize DemoGen mutations on the site's MariaDB primary."""

import signal
from contextlib import contextmanager
from functools import wraps
from threading import current_thread, main_thread

import frappe

LOCK = "concat('osduo-demogen:', md5(database()))"


class DemoDataError(Exception):
	"""A failure with a message intended for the operator."""


class Terminated(KeyboardInterrupt):
	"""A graceful termination request."""


def busy():
	return frappe.db.sql(f"select is_used_lock({LOCK})")[0][0] is not None


def require_idle():
	if busy():
		raise DemoDataError("An OSDuo DemoGen operation is executing on this site.")


def authorized():
	return frappe.conf.get("osduo_demo_gen_enabled") in (1, "1")


def require_authorized():
	if not authorized():
		raise DemoDataError("This site has not authorized OSDuo DemoGen mutations.")
	if frappe.conf.get("osduo_demo_gen_egress_isolated") not in (1, "1"):
		raise DemoDataError("Configure outbound isolation for this dedicated demo site before enabling generation.")


def check_integrations():
	allowed = {"frappe", "erpnext", "osduo_demo_gen", "india_compliance", "hrms", "crm", "payments"}
	installed = set(frappe.get_installed_apps())
	if installed - allowed:
		raise DemoDataError("Unreviewed installed apps: " + ", ".join(sorted(installed - allowed)))
	for doctype, filters in (
		("Webhook", {"enabled": 1}),
		("Payment Gateway Account", {}),
	):
		if frappe.db.exists("DocType", doctype) and frappe.db.exists(doctype, filters):
			raise DemoDataError(f"Integration isolation requires no active {doctype} configuration.")
	standard_email = {"Material Request Receipt Notification", "Notification for new fiscal year"}
	for notification in frappe.get_all("Notification", filters={"enabled": 1}, fields=["name", "channel", "is_standard"]):
		if not (notification.name in standard_email and notification.channel == "Email" and notification.is_standard):
			raise DemoDataError("Integration isolation requires custom notifications to be disabled.")
	if "india_compliance" in installed and frappe.db.get_single_value("GST Settings", "enable_api"):
		raise DemoDataError("The India Compliance GST API must be disabled on the demo site.")


@contextmanager
def isolated_flags():
	names = {"mute_emails": True, "disable_email_queue": True}
	before = {name: frappe.flags[name] for name in names if name in frappe.flags}
	frappe.flags.update(names)
	try:
		yield
	finally:
		for name in names:
			frappe.flags.pop(name, None)
		frappe.flags.update(before)


@contextmanager
def graceful_signals():
	def terminate(_signum, _frame):
		raise Terminated("SIGTERM")

	# RQ and bench run mutations in the process's main thread.
	previous = None
	if current_thread() is main_thread():
		previous = signal.signal(signal.SIGTERM, terminate)
	try:
		yield
	finally:
		if previous is not None:
			signal.signal(signal.SIGTERM, previous)


@contextmanager
def site_lock():
	db = frappe.db
	# Acquire and write through the same session. Disable driver reconnection so
	# a dropped connection cannot continue writing after losing the advisory lock.
	db.sql("select 1")
	conn = db._conn
	previous = conn.auto_reconnect
	conn.auto_reconnect = False
	try:
		claimed = db.sql(f"select get_lock({LOCK}, 0)")[0][0]
		if claimed != 1:
			raise DemoDataError("Could not acquire the OSDuo DemoGen site lock.")
		try:
			yield
		except BaseException:
			if conn.open:
				db.rollback()
			raise
		finally:
			if conn.open:
				db.sql(f"select release_lock({LOCK})")
	finally:
		conn.auto_reconnect = previous


def recover_abandoned():
	from osduo_demo_gen.registry import Run, active_runs

	for row in active_runs():
		if row.status in ("Running", "Uninstalling"):
			status = "Interrupted" if row.status == "Running" else "Removal Failed"
			Run(row.name).set_status(status, error="Previous execution ended without releasing its run cleanly.")


def mutation(fn):
	@wraps(fn)
	def run(*args, **kwargs):
		require_authorized()
		with site_lock(), graceful_signals(), isolated_flags():
			check_integrations()
			recover_abandoned()
			return fn(*args, **kwargs)

	return run
