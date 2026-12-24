"""Install-time demo-site configuration and integration preflight consistency."""

from importlib.util import find_spec
from unittest import SkipTest
from unittest.mock import patch

if not find_spec("frappe"):
	raise SkipTest("requires Frappe")

import frappe
from frappe.tests import UnitTestCase

from osduo_demo_gen import coordinator, install


class TestDemoSiteConfiguration(UnitTestCase):
	def test_configure_demo_site_authorizes_and_clears_known_blockers(self):
		blockers = [
			coordinator.IntegrationBlocker("disable", "Webhook", "WH-1", "enabled", 0, "Webhook WH-1"),
			coordinator.IntegrationBlocker("delete", "Payment Gateway Account", "PG-1", None, 0, "PG-1"),
			coordinator.IntegrationBlocker("single", "GST Settings", "enable_api", None, 0, "Enable API"),
			coordinator.IntegrationBlocker("disable", "Workflow", "WF-1", "send_email_alert", 0, "WF-1"),
			coordinator.IntegrationBlocker("disable", "Server Script", "SS-1", "disabled", 1, "SS-1"),
			coordinator.IntegrationBlocker("disable", "Notification", "N-1", "enabled", 0, "N-1"),
			coordinator.IntegrationBlocker("manual", "unknown_app", "doc_events", None, 0, "unknown_app hooks"),
		]
		with (
			patch.dict(frappe.conf, {"osduo_demo_gen_enabled": 0}, clear=False),
			patch.object(coordinator, "authorized", return_value=False),
			patch.object(coordinator, "integration_blockers", return_value=blockers),
			patch.object(coordinator, "check_integrations") as verify,
			patch("frappe.installer.update_site_config") as update_config,
			patch.object(frappe.db, "delete") as delete,
			patch.object(frappe.db, "set_single_value") as set_single,
			patch.object(frappe.db, "set_value") as set_value,
			patch.object(frappe.db, "commit") as commit,
		):
			changes = install.configure_demo_site()
		update_config.assert_called_once_with("osduo_demo_gen_enabled", 1)
		self.assertEqual(frappe.conf["osduo_demo_gen_enabled"], 1)
		delete.assert_called_once_with("Payment Gateway Account", {"name": "PG-1"})
		set_single.assert_called_once_with("GST Settings", "enable_api", 0)
		self.assertEqual(set_value.call_count, 4)
		set_value.assert_any_call("Webhook", "WH-1", "enabled", 0, update_modified=False)
		set_value.assert_any_call("Workflow", "WF-1", "send_email_alert", 0, update_modified=False)
		set_value.assert_any_call("Server Script", "SS-1", "disabled", 1, update_modified=False)
		set_value.assert_any_call("Notification", "N-1", "enabled", 0, update_modified=False)
		commit.assert_called_once()
		verify.assert_called_once()
		self.assertEqual(len(changes), 7)
		self.assertFalse(any("unknown_app" in line for line in changes))

	def test_configure_demo_site_respects_opt_out(self):
		with (
			patch.dict(frappe.conf, {"osduo_demo_gen_auto_configure": 0}),
			patch.object(coordinator, "integration_blockers") as blockers,
			patch("frappe.installer.update_site_config") as update_config,
		):
			self.assertEqual(install.configure_demo_site(), [])
		blockers.assert_not_called()
		update_config.assert_not_called()

	def test_after_install_reports_unfixable_integrations_without_failing_install(self):
		with (
			patch.object(install, "configure_demo_site", side_effect=coordinator.DemoDataError("unknown_app hooks")),
			patch.object(frappe, "log_error") as log_error,
			patch.object(frappe, "errprint") as errprint,
		):
			install.after_install()
		log_error.assert_called_once()
		self.assertIn("unknown_app hooks", errprint.call_args.args[0])

	def test_integration_blockers_cover_every_preflight_category(self):
		def active(doctype, filters):
			return {
				"Webhook": "WH-1",
				"Payment Gateway Account": "PG-1",
				"Google Calendar": "GC-1",
				"Google Contacts": "GC-2",
				"Workflow": "WF-1",
				"Flow Trigger": "FT-1",
				"Server Script": "SS-1",
			}.get(doctype)

		with (
			patch.dict(frappe.conf, {"server_script_enabled": 1}),
			patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext", "india_compliance", "unknown_app"]),
			patch.object(coordinator, "_active_record", side_effect=active),
			patch.object(frappe.db, "get_single_value", return_value=1),
			patch.object(frappe, "get_hooks", return_value={"doc_events": {"*": ["unknown_app.hook"]}}),
			patch.object(frappe, "get_all", return_value=[
				frappe._dict(name="Exit Interview Scheduled", channel="Email", is_standard=1, event="Days Before"),
			]),
		):
			blockers = list(coordinator.integration_blockers())
			with self.assertRaisesRegex(coordinator.DemoDataError, "Webhook WH-1"):
				coordinator.check_integrations()
		self.assertEqual(
			[(b.action, b.doctype, b.name, b.field, b.value) for b in blockers],
			[
				("disable", "Webhook", "WH-1", "enabled", 0),
				("delete", "Payment Gateway Account", "PG-1", None, 0),
				("single", "Google Calendar", "push_to_google_calendar", None, 0),
				("single", "Google Contacts", "push_to_google_contacts", None, 0),
				("disable", "Workflow", "WF-1", "send_email_alert", 0),
				("disable", "Flow Trigger", "FT-1", "enabled", 0),
				("disable", "Server Script", "SS-1", "disabled", 1),
				("single", "GST Settings", "enable_api", None, 0),
				("manual", "unknown_app", "doc_events", None, 0),
				("disable", "Notification", "Exit Interview Scheduled", "enabled", 0),
			],
		)
		self.assertIn("Exit Interview Scheduled", blockers[-1].message)
