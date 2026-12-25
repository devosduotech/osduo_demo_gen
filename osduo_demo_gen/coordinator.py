"""Serialize DemoGen mutations on the site's MariaDB primary."""

import signal
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from threading import Lock, current_thread, main_thread

import frappe

LOCK = "concat('osduo-demogen:', md5(database()))"
_mail_lock = Lock()
_mail_users = 0
_original_mail_process = None
_MUTE_QUEUE_FLAG = "osduo_demo_gen_mute_email_queue"
# Companion apps reviewed for scoped hook suppression during demo mutations only.
# Their hooks are active again as soon as the mutation finishes.
# kamra (Kamra PMS) and its required payments app were reviewed for the India hotel
# pack; Kamra's outbound channel/webhook hooks are on Kamra DocTypes and are
# suppressed during mutations. Scheduled/request-context hooks remain the operator's.
REVIEWED_COMPANIONS = frozenset({"hrms", "crm", "kamra", "payments"})
SCOPED_HOOKS = ("doc_events", "override_doctype_class", "extend_doctype_class", "before_job", "after_job")
_companion_scope = ContextVar("demogen_companion_hooks", default=False)
_companion_lock = Lock()
_companion_users = 0
_original_get_hooks = None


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


@dataclass(frozen=True)
class IntegrationBlocker:
	"""One blocking site configuration, with the action install-time setup can take."""

	action: str  # "disable", "single", "delete", or "manual"
	doctype: str
	name: str
	field: str | None
	value: int
	message: str


def integration_blockers():
	"""Yield the site's blocking configurations in preflight order."""
	installed = set(frappe.get_installed_apps())
	for doctype, filters, action in (
		("Webhook", {"enabled": 1}, "Disable enabled Webhooks or use a separate demo site."),
		("Payment Gateway Account", {}, "Use a demo site without Payment Gateway Accounts."),
		("Google Calendar", {"push_to_google_calendar": 1}, "Turn off Push to Google Calendar on the demo site."),
		("Google Contacts", {"push_to_google_contacts": 1}, "Turn off Push to Google Contacts on the demo site."),
		("Workflow", {"is_active": 1, "send_email_alert": 1}, "Turn off email alerts for active Workflows."),
		("Flow Trigger", {"enabled": 1, "event": "DocType Event"}, "Disable enabled DocType Event Flow Triggers."),
	):
		if record := _active_record(doctype, filters):
			if doctype == "Payment Gateway Account":
				yield IntegrationBlocker("delete", doctype, record, None, 0,
					f"Demo operations are blocked by {doctype} {record}. {action}")
			elif doctype in ("Google Calendar", "Google Contacts"):
				field = "push_to_google_calendar" if doctype == "Google Calendar" else "push_to_google_contacts"
				yield IntegrationBlocker("single", doctype, field, None, 0,
					f"Demo operations are blocked by {doctype} {record}. {action}")
			else:
				field = "send_email_alert" if doctype == "Workflow" else "enabled"
				yield IntegrationBlocker("disable", doctype, record, field, 0,
					f"Demo operations are blocked by {doctype} {record}. {action}")
	if frappe.conf.get("server_script_enabled") and (
		script := _active_record("Server Script", {"disabled": 0, "script_type": ["in", ("DocType Event", "Permission Query")]})
	):
		yield IntegrationBlocker("disable", "Server Script", script, "disabled", 1,
			f"Disable active Server Script {script} or use a demo site without document scripts.")
	if "india_compliance" in installed and frappe.db.get_single_value("GST Settings", "enable_api"):
		yield IntegrationBlocker("single", "GST Settings", "enable_api", None, 0,
			"Disable Enable API in GST Settings before running DemoGen.")

	# Inspect execution capabilities, not the mere presence of a companion app.
	# Unknown document hooks can also run on implicit documents during cleanup.
	# Reviewed companions have their document hooks and class overrides scoped out by
	# @mutation; their scheduled jobs and manual Desk work remain untouched.
	reviewed = {"frappe", "erpnext", "osduo_demo_gen", "india_compliance"}
	for app in sorted(installed - reviewed - REVIEWED_COMPANIONS):
		hooks = frappe.get_hooks(app_name=app)
		for hook in ("doc_events", "override_doctype_class", "extend_doctype_class", "before_job", "after_job"):
			if hooks.get(hook):
				yield IntegrationBlocker("manual", app, hook, None, 0,
					f"App {app} registers {hook} hooks that DemoGen cannot isolate. "
					"Use a demo site without this app or have the integration reviewed for supported use.")

	standard_email = {"Material Request Receipt Notification", "Notification for new fiscal year"}
	document_events = {"New", "Save", "Submit", "Cancel", "Value Change", "Method", "Custom"}
	for notification in frappe.get_all("Notification", filters={"enabled": 1}, fields=["name", "channel", "is_standard", "event"]):
		if notification.channel == "System Notification":
			if notification.event in document_events or not _active_record("Email Account", {"enable_outgoing": 1}):
				continue
		elif (
			notification.name in standard_email and notification.channel == "Email"
			and notification.is_standard and notification.event in document_events
		):
			continue
		yield IntegrationBlocker("disable", "Notification", notification.name, "enabled", 0,
			f"Disable Notification {notification.name} ({notification.channel}, {notification.event}) before running DemoGen. "
			"External delivery or a later scheduled email cannot be suppressed reliably.")


def check_integrations():
	for blocker in integration_blockers():
		raise DemoDataError(blocker.message)


def _active_record(doctype, filters):
	if frappe.db.exists("DocType", doctype):
		return frappe.db.exists(doctype, filters)


@contextmanager
def isolated_flags():
	names = {"mute_emails": True, "disable_email_queue": True, _MUTE_QUEUE_FLAG: True}
	before = {name: frappe.flags[name] for name in names if name in frappe.flags}
	frappe.flags.update(names)
	try:
		with _guard_mail_queue():
			yield
	finally:
		for name in names:
			frappe.flags.pop(name, None)
		frappe.flags.update(before)


def _guarded_mail_process(original):
	@wraps(original)
	def process(*args, **kwargs):
		if getattr(frappe.local, "flags", {}).get(_MUTE_QUEUE_FLAG):
			return None
		return original(*args, **kwargs)

	return process


@contextmanager
def _guard_mail_queue():
	"""Mute Frappe v16's queue builder as well as delivery, only for this execution."""
	from frappe.email.doctype.email_queue.email_queue import QueueBuilder

	global _mail_users, _original_mail_process
	with _mail_lock:
		if not _mail_users:
			_original_mail_process = QueueBuilder.process
			QueueBuilder.process = _guarded_mail_process(_original_mail_process)
		_mail_users += 1
	try:
		yield
	finally:
		with _mail_lock:
			_mail_users -= 1
			if not _mail_users:
				QueueBuilder.process = _original_mail_process
				_original_mail_process = None


def _filter_companion_hooks(value):
	prefixes = tuple(f"{app}." for app in REVIEWED_COMPANIONS)
	if isinstance(value, str):
		return None if value.startswith(prefixes) else value
	if isinstance(value, dict):
		out = {}
		for key, item in value.items():
			filtered = _filter_companion_hooks(item)
			if filtered not in (None, [], {}):
				out[key] = filtered
		return out
	if isinstance(value, (list, tuple)):
		out = [item for item in (_filter_companion_hooks(v) for v in value) if item not in (None, [], {})]
		return type(value)(out) if isinstance(value, tuple) else out
	return value


def _without_companion_hooks(original):
	@wraps(original)
	def get_hooks(hook=None, default="_KEEP_DEFAULT_LIST", app_name=None):
		result = original(hook=hook, default=default, app_name=app_name)
		if app_name is not None or not _companion_scope.get():
			return result
		if hook is not None:
			return _filter_companion_hooks(result) if hook in SCOPED_HOOKS else result
		return frappe._dict({
			name: (_filter_companion_hooks(value) if name in SCOPED_HOOKS else value)
			for name, value in result.items()
		})

	return get_hooks


@contextmanager
def scoped_companion_hooks():
	"""Scope out reviewed companion hooks for this execution context only."""
	global _companion_users, _original_get_hooks
	token = _companion_scope.set(True)
	with _companion_lock:
		if not _companion_users:
			_original_get_hooks = frappe.get_hooks
			frappe.get_hooks = _without_companion_hooks(_original_get_hooks)
		_companion_users += 1
	saved_doc_events = getattr(frappe.local, "doc_events_hooks", None)
	if hasattr(frappe.local, "doc_events_hooks"):
		del frappe.local.doc_events_hooks
	try:
		yield
	finally:
		if saved_doc_events is None:
			if hasattr(frappe.local, "doc_events_hooks"):
				del frappe.local.doc_events_hooks
		else:
			frappe.local.doc_events_hooks = saved_doc_events
		with _companion_lock:
			_companion_users -= 1
			if not _companion_users:
				frappe.get_hooks = _original_get_hooks
				_original_get_hooks = None
		_companion_scope.reset(token)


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
		from osduo_demo_gen.jobs import inline_jobs

		require_authorized()
		with (
			site_lock(),
			graceful_signals(),
			isolated_flags(),
			scoped_companion_hooks(),
			inline_jobs({
				"frappe.desk.doctype.notification_log.notification_log.make_notification_logs",
			}),
		):
			check_integrations()
			recover_abandoned()
			return fn(*args, **kwargs)

	return run
