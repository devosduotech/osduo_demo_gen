import json
import signal
from importlib.util import find_spec
from unittest import SkipTest
from unittest.mock import Mock, patch

if not find_spec("frappe"):
	raise SkipTest("requires Frappe and a disposable MariaDB site")

import frappe
from frappe.tests import UnitTestCase

from osduo_demo_gen import api, coordinator, service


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

	def test_authorization_and_integrations_are_hard_refusals(self):
		with patch.dict(frappe.conf, {"osduo_demo_gen_enabled": 0}, clear=False):
			with self.assertRaisesRegex(coordinator.DemoDataError, "not authorized"):
				service.install(country="IN", force=True)
			with self.assertRaises(coordinator.DemoDataError):
				service.uninstall(confirmed=True)
		with (
			patch.object(frappe, "get_installed_apps", return_value=["erpnext", "unknown_app"]),
			self.assertRaisesRegex(coordinator.DemoDataError, "unknown_app"),
		):
			coordinator.check_integrations()
		with (
			patch.object(frappe, "get_installed_apps", return_value=["frappe", "erpnext"]),
			patch.object(frappe.db, "exists", return_value=True),
			self.assertRaisesRegex(coordinator.DemoDataError, "Webhook"),
		):
			coordinator.check_integrations()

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
