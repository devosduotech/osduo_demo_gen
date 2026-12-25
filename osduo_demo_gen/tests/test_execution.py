import json
import signal
from contextvars import Context
from importlib.util import find_spec
from unittest import SkipTest
from unittest.mock import Mock, patch

if not find_spec("frappe"):
	raise SkipTest("requires Frappe and a disposable MariaDB site")

import frappe
from frappe.tests import UnitTestCase

from osduo_demo_gen import api, coordinator, jobs, optional_adapters, service


class TestExecution(UnitTestCase):
	def test_resume_requires_same_inputs_and_pack_revision(self):
		params = {key: None for key in service.INPUT_KEYS}
		params.update(pack="furniture_store", pack_version=1, size="small", seed=17, company="Demo")
		row = frappe._dict(name="RUN-TEST", status="Interrupted", company="Demo", pack=params["pack"],
			size=params["size"], params=json.dumps(params))
		with patch.object(service, "active_runs", return_value=[row]), patch.object(service, "Run") as run:
			result = service.find_resumable(params)
			self.assertIs(result, run.return_value)
			for changed in ({"seed": 18}, {"company": "Unrelated"}, {"pack_version": 2}):
				with self.assertRaises(service.DemoDataError):
					service.find_resumable({**params, **changed})
			row.status = "Completed"
			run.return_value.gaps.return_value = ["T:missing"]
			self.assertIs(service.find_resumable(params), run.return_value)
			run.return_value.gaps.return_value = []
			with self.assertRaisesRegex(service.DemoDataError, "already installed"):
				service.find_resumable(params)
			row.status = "Removal Failed"
			with self.assertRaises(service.DemoDataError):
				service.find_resumable(params)

	def test_existing_unrelated_company_is_rejected(self):
		with patch.object(frappe.db, "exists", return_value=True):
			with self.assertRaisesRegex(service.DemoDataError, "already exists"):
				service.validate_new_company({"company": "Existing", "use_wizard_company": False})

	def test_lock_excludes_an_independent_connection_across_commit(self):
		other = frappe.db.get_connection()
		try:
			with other.cursor() as cursor:
				with coordinator.site_lock():
					frappe.db.commit()
					cursor.execute(f"select get_lock({coordinator.LOCK}, 0)")
					self.assertEqual(cursor.fetchone()[0], 0)
					self.assertTrue(api.get_state()["job"]["active"])
				cursor.execute(f"select get_lock({coordinator.LOCK}, 0)")
				self.assertEqual(cursor.fetchone()[0], 1)
				with self.assertRaises(coordinator.DemoDataError), coordinator.site_lock():
					self.fail("Acquired a lock held by an independent connection")
				cursor.execute(f"select release_lock({coordinator.LOCK})")
				self.assertEqual(cursor.fetchone()[0], 1)
		finally:
			other.close()
		self.assertFalse(coordinator.busy())

	def test_detects_abandoned_generation_and_removal(self):
		rows = [frappe._dict(name="A", status="Running"), frappe._dict(name="B", status="Uninstalling")]
		generation, removal = Mock(), Mock()
		with (
			patch("osduo_demo_gen.registry.active_runs", return_value=rows),
			patch("osduo_demo_gen.registry.Run", side_effect=[generation, removal]) as run_cls,
		):
			with coordinator.site_lock():
				coordinator.recover_abandoned()
			self.assertEqual([call.args[0] for call in run_cls.call_args_list], ["A", "B"])
			self.assertEqual(generation.set_status.call_args.args, ("Interrupted",))
			self.assertEqual(removal.set_status.call_args.args, ("Removal Failed",))

	def test_authorization_is_a_hard_refusal_at_each_mutation_entry_point(self):
		with patch.dict(frappe.conf, {"osduo_demo_gen_enabled": 0}, clear=False):
			with self.assertRaisesRegex(coordinator.DemoDataError, "not authorized"):
				service.install(country="IN", force=True)
			with self.assertRaises(coordinator.DemoDataError):
				service.uninstall(confirmed=True)
			for action, args in ((api.start_install, ("IN",)), (api.resume_install, ("test",)),
				(api.start_uninstall, ("test", "test"))):
				with self.subTest(action=action.__name__), self.assertRaisesRegex(coordinator.DemoDataError, "not authorized"):
					action(*args)
			with patch.object(jobs, "get_live", return_value={}), patch.object(jobs, "set_live") as publish:
				jobs.install_job(country="IN")
				self.assertIn("not authorized", publish.call_args.args[0]["error"])

	def test_legacy_egress_flags_do_not_affect_authorization(self):
		for legacy in ({}, {"osduo_demo_gen_egress_isolated": 0}, {"osduo_demo_gen_egress_isolated": 1}):
			with self.subTest(legacy=legacy), patch.dict(frappe.conf, clear=False):
				frappe.conf.pop("osduo_demo_gen_egress_isolated", None)
				frappe.conf.update(osduo_demo_gen_enabled=1, **legacy)
				with patch.object(coordinator, "check_integrations"), patch.object(coordinator, "recover_abandoned"):
					mutate = coordinator.mutation(lambda: "authorized")
					self.assertEqual(mutate(), "authorized")

	def test_integration_risks_block_mutation_and_workers(self):
		with patch.dict(frappe.conf, {"osduo_demo_gen_enabled": 1}), patch.object(
			coordinator, "_active_record", side_effect=lambda doctype, filters: "test" if doctype == "Webhook" else None,
		):
			with self.assertRaisesRegex(coordinator.DemoDataError, "Webhook test"):
				service.install(country="IN", force=True)
			with self.assertRaisesRegex(coordinator.DemoDataError, "Webhook test"):
				jobs.enqueue("install", "osduo_demo_gen.jobs.install_job", country="IN")
			with patch.object(jobs, "get_live", return_value={}), patch.object(jobs, "set_live") as publish:
				jobs.uninstall_job("test")
				self.assertIn("Webhook test", publish.call_args.args[0]["error"])

	def test_companions_are_screened_by_hooks_and_not_installation_status(self):
		with (
			patch.object(frappe, "get_installed_apps", return_value=["erpnext", "unknown_app"]),
			patch.object(coordinator, "_active_record", return_value=None),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(frappe, "get_hooks", return_value={}) as hooks,
		):
			coordinator.check_integrations()
			hooks.return_value = {"doc_events": {"*": {"on_update": ["unknown_app.email"]}}}
			with self.assertRaisesRegex(coordinator.DemoDataError, "unknown_app.*doc_events"):
				coordinator.check_integrations()

	def test_reviewed_companion_hooks_are_scoped_during_mutations(self):
		hooks = frappe._dict(
			doc_events={
				"Company": ["hrms.overrides.company.make_company_fixtures", "frappe.erpnext.company.validate"],
				"Sales Order": ["crm.integrations.erpnext.deal_outcomes.sales_order_submitted"],
				"Reservation": ["kamra.channel_manager.on_reservation_change", "kamra.webhooks.on_reservation_insert"],
				"*": {"before_validate": "kamra.guest_contact.keep_hidden_contact"},
			},
			override_doctype_class={"Payment Entry": "hrms.overrides.employee_payment_entry.EmployeePaymentEntry"},
			extend_doctype_class={
				"Assignment Rule": ["crm.overrides.assignment_rule.CRMAssignmentRule"],
				"File": "kamra.authz.GuestFile",
				"Web Form": "payments.overrides.payment_webform.PaymentWebForm",
			},
			before_job=["crm.utils.before_job", "kamra.session_guard.skip_job_of_disabled_user"],
			after_job=["hrms.telemetry.after_job"],
		)
		def load_hooks(hook=None, default="_KEEP_DEFAULT_LIST", app_name=None):
			if app_name is not None:
				return frappe._dict(doc_events=hooks.doc_events)
			if hook is not None:
				return hooks.get(hook, [] if default == "_KEEP_DEFAULT_LIST" else default)
			return hooks

		with (
			patch.object(frappe, "get_installed_apps", return_value=[
				"frappe", "erpnext", "hrms", "crm", "kamra", "payments",
			]),
			patch.object(coordinator, "_active_record", return_value=None),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(frappe, "get_hooks", side_effect=load_hooks),
		):
			original = frappe.get_hooks
			coordinator.check_integrations()
			with coordinator.scoped_companion_hooks():
				self.assertEqual(frappe.get_hooks("doc_events"), {"Company": ["frappe.erpnext.company.validate"]})
				for hook in ("override_doctype_class", "extend_doctype_class", "before_job", "after_job"):
					self.assertFalse(frappe.get_hooks(hook), hook)
				self.assertEqual(frappe.get_hooks(app_name="crm").doc_events["Sales Order"],
					["crm.integrations.erpnext.deal_outcomes.sales_order_submitted"])
				# Other contexts in the same process keep their companion hooks.
				Context().run(lambda: self.assertEqual(frappe.get_hooks("doc_events"), hooks.doc_events))
				@coordinator.mutation
				def read_hooks():
					return frappe.get_hooks("doc_events")
				with patch.object(coordinator, "require_authorized"):
					self.assertEqual(read_hooks(), {"Company": ["frappe.erpnext.company.validate"]})
			self.assertIs(frappe.get_hooks, original)
			self.assertEqual(frappe.get_hooks("doc_events"), hooks.doc_events)

	def test_unknown_companion_hooks_still_block_with_reviewed_companions_installed(self):
		with (
			patch.object(frappe, "get_installed_apps", return_value=[
				"frappe", "erpnext", "hrms", "crm", "kamra", "payments", "unknown_app",
			]),
			patch.object(coordinator, "_active_record", return_value=None),
			patch.object(frappe, "get_all", return_value=[]),
			patch.object(frappe, "get_hooks", return_value=frappe._dict(
				doc_events={"Sales Order": ["unknown_app.email"]},
			)),
		):
			with self.assertRaisesRegex(coordinator.DemoDataError, "unknown_app.*doc_events"):
				coordinator.check_integrations()
			with coordinator.scoped_companion_hooks():
				with self.assertRaisesRegex(coordinator.DemoDataError, "unknown_app.*doc_events"):
					coordinator.check_integrations()

	def test_known_outbound_configurations_are_refused(self):
		for doctype in ("Payment Gateway Account", "Google Calendar", "Google Contacts", "Workflow", "Flow Trigger", "Server Script"):
			with (
				self.subTest(doctype=doctype),
				patch.dict(frappe.conf, {"server_script_enabled": 1}),
				patch.object(coordinator, "_active_record",
					side_effect=lambda dt, filters: "test" if dt == doctype else None),
				self.assertRaisesRegex(coordinator.DemoDataError, f"{doctype} test"),
			):
				coordinator.check_integrations()
		with (
			patch.object(coordinator, "_active_record", return_value=None),
			patch.object(frappe, "get_installed_apps", return_value=["india_compliance"]),
			patch.object(frappe.db, "get_single_value", return_value=1),
			self.assertRaisesRegex(coordinator.DemoDataError, "Enable API in GST Settings"),
		):
			coordinator.check_integrations()

	def test_system_notifications_are_permitted_but_external_channels_are_blocked(self):
		with (
			patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]),
			patch.object(coordinator, "_active_record", return_value=None),
			patch.object(frappe, "get_all") as notifications,
		):
			for channel in ("System Notification", "Email", "SMS", "WhatsApp", "Slack"):
				with self.subTest(channel=channel):
					notifications.return_value = [frappe._dict(name="Test", channel=channel, event="New", is_standard=0)]
					if channel == "System Notification":
						coordinator.check_integrations()
					else:
						with self.assertRaisesRegex(coordinator.DemoDataError, f"Notification Test.*{channel}"):
							coordinator.check_integrations()

	def test_configure_demo_site_clears_real_site_blockers(self):
		from uuid import uuid4

		from osduo_demo_gen import install

		tag = uuid4().hex[:8]
		webhook = frappe.get_doc({
			"doctype": "Webhook",
			"name": f"DemoGen Configure Test {tag}",
			"webhook_doctype": "ToDo",
			"request_url": "https://example.invalid/demo-gen-test",
			"request_method": "POST",
			"enabled": 1,
		}).insert(ignore_permissions=True)

		notification = frappe.get_doc({
			"doctype": "Notification",
			"document_type": "ToDo",
			"event": "Save",
			"channel": "Email",
			"subject": f"DemoGen Configure Test {tag}",
			"message": "Test",
			"enabled": 1,
		}).insert(ignore_permissions=True)

		def cleanup():
			frappe.db.delete("Webhook", {"name": webhook.name})
			frappe.db.delete("Notification", {"name": notification.name})
			frappe.db.commit()

		self.addCleanup(cleanup)

		india = "india_compliance" in frappe.get_installed_apps()
		original_api = frappe.db.get_single_value("GST Settings", "enable_api") if india else None
		if original_api is not None:
			frappe.db.set_single_value("GST Settings", "enable_api", 1)
			self.addCleanup(lambda: (frappe.db.set_single_value("GST Settings", "enable_api", original_api), frappe.db.commit()))

		with patch.dict(frappe.conf, {"osduo_demo_gen_enabled": 1}):
			with self.assertRaisesRegex(coordinator.DemoDataError, webhook.name):
				coordinator.check_integrations()
			changes = install.configure_demo_site()
		self.assertTrue(any(webhook.name in line for line in changes))
		self.assertTrue(any(notification.name in line for line in changes))
		self.assertFalse(frappe.db.get_value("Webhook", webhook.name, "enabled"))
		self.assertFalse(frappe.db.get_value("Notification", notification.name, "enabled"))
		if original_api is not None:
			self.assertFalse(frappe.db.get_single_value("GST Settings", "enable_api"))

	def test_internal_notification_jobs_run_inline_under_email_flags(self):
		name = "frappe.desk.doctype.notification_log.notification_log.make_notification_logs"
		enqueue = Mock()
		with patch.object(frappe, "enqueue", enqueue), coordinator.isolated_flags(), jobs.inline_jobs({name}):
			self.assertTrue(frappe.are_emails_muted())
			frappe.enqueue(name, enqueue_after_commit=True)
			enqueue.assert_called_once_with(name, now=True)
			Context().run(frappe.enqueue, name, enqueue_after_commit=True)
			enqueue.assert_called_with(name, enqueue_after_commit=True)

	def test_demo_email_does_not_create_an_outgoing_queue_record(self):
		from frappe.email.doctype.email_queue.email_queue import QueueBuilder

		before = frappe.db.count("Email Queue")
		with patch.object(QueueBuilder, "process", return_value="unrelated queue") as original:
			with coordinator.isolated_flags(), patch.dict(frappe.conf, {"mute_emails": 0}):
				result = frappe.sendmail(recipients=["test@example.invalid"], message="Test")
				self.assertIsNone(result)
				self.assertIsNone(QueueBuilder.process(Mock()))
				original.assert_not_called()
				with patch.dict(frappe.flags, {coordinator._MUTE_QUEUE_FLAG: False}):
					self.assertEqual(QueueBuilder.process(Mock()), "unrelated queue")
			self.assertIs(QueueBuilder.process, original)
		self.assertEqual(frappe.db.count("Email Queue"), before)

	def test_optional_adapter_limitations_are_independent_of_installed_schemas(self):
		with (
			patch.object(frappe, "get_installed_apps", return_value=["hrms", "crm"]),
			patch.object(frappe.db, "exists", side_effect=lambda dt, name: name != "CRM Deal"),
			patch.object(frappe, "get_meta", return_value=Mock(has_field=lambda field: field != "employee_name")),
		):
			report = optional_adapters.report()
		self.assertTrue(report["hrms"]["installed"])
		self.assertEqual(report["hrms"]["missing_fields"], ["Employee.employee_name"])
		self.assertEqual(report["hrms"]["reason"], "HRMS demo data generation is not implemented in this release.")
		self.assertTrue(report["frappe_crm"]["installed"])
		self.assertEqual(report["frappe_crm"]["missing_doctypes"], ["CRM Deal"])
		self.assertEqual(report["frappe_crm"]["reason"], "Frappe CRM demo data generation is not implemented in this release. "
			"Standard ERPNext CRM generation is supported.")

	def test_flags_and_signal_handlers_are_restored(self):
		with patch.dict(frappe.flags, {"mute_emails": False}, clear=True):
			with self.assertRaisesRegex(ValueError, "interrupt"), coordinator.isolated_flags():
				self.assertTrue(frappe.flags.mute_emails)
				raise ValueError("interrupt")
			self.assertEqual(dict(frappe.flags), {"mute_emails": False})
		previous = signal.getsignal(signal.SIGTERM)
		with self.assertRaises(coordinator.Terminated), coordinator.graceful_signals():
			signal.raise_signal(signal.SIGTERM)
		self.assertEqual(signal.getsignal(signal.SIGTERM), previous)

	def test_preview_requires_administrative_permission(self):
		with patch.object(frappe, "only_for", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				api.preview_install("IN")
			with self.assertRaises(frappe.PermissionError):
				api.preview_uninstall("RUN-TEST")
