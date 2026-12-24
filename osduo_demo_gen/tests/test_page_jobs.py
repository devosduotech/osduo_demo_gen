"""The desk page's jobs, run inline: no worker needed.

install_job and uninstall_job call the same service functions as the CLI. This checks
what the page relies on: the live state (status, progress, log lines), the run, and
the registry. It commits (an install always does) and removes what it created, like
the smoke test.
"""

from importlib.util import find_spec
from unittest import SkipTest

if not find_spec("frappe"):
	raise SkipTest("requires an authorized ERPNext site")

import frappe
from frappe.tests import UnitTestCase

from osduo_demo_gen import jobs
from osduo_demo_gen.registry import Run, active_runs


def country_for_site() -> str:
	return "IN" if "india_compliance" in frappe.get_installed_apps() else "US"


class TestNeedsForce(UnitTestCase):
	def test_cli_message_and_page_question(self):
		from osduo_demo_gen.service import NeedsForce

		e = NeedsForce("This site already has transactions:\n  A: 1 document", "Installing needs --force.", "Install anyway?")
		self.assertIn("--force", str(e))
		self.assertNotIn("--force", e.reason)
		self.assertEqual(e.question, "Install anyway?")


class TestPageJobs(UnitTestCase):
	def test_install_and_uninstall_jobs(self):
		if not frappe.conf.get("osduo_demo_gen_enabled"):
			self.skipTest("requires an authorized ERPNext site")
		if active_runs():
			self.skipTest("a demo run is installed on this site; the test needs none")
		fields = ["name", "parent", "company", "default_account"]
		payment_mappings = frappe.get_all("Mode of Payment Account", fields=fields, order_by="name")
		jobs.set_live({"action": "install", "status": "queued", "user": frappe.session.user, "lines": []}, publish=False)
		jobs.install_job(country=country_for_site(), size="small", seed=5, force=True)

		live = jobs.get_live()
		self.assertEqual(live.get("status"), "done", live.get("error"))
		self.assertTrue(live.get("run"))
		self.assertTrue(live.get("lines"))
		self.assertEqual(live.get("done"), live.get("total"))
		self.assertEqual(live.get("verb"), "documents written")
		run = Run(live["run"])
		self.assertEqual(run.doc.status, "Completed")
		self.assertGreater(run.totals().get("Submitted", 0), 50)
		reused = run.records(states=("Reused",))
		self.assertTrue(reused)

		from osduo_demo_gen import api

		state = api.get_state()
		self.assertEqual([r.name for r in state["runs"]], [run.name])
		self.assertFalse(state["runs"][0].stopped)

		jobs.uninstall_job(run_name=run.name)
		live = jobs.get_live()
		self.assertEqual(live.get("status"), "done", live.get("error"))
		self.assertEqual(live.get("action"), "uninstall")
		self.assertEqual(frappe.db.get_value("Demo Data Run", run.name, "status"), "Uninstalled")
		self.assertEqual(payment_mappings, frappe.get_all("Mode of Payment Account", fields=fields, order_by="name"))
		for record in reused:
			self.assertTrue(frappe.db.exists(record.ref_doctype, record.ref_name), record.ref_name)
		checks = api.verify(run.name)["checks"]
		self.assertTrue(all(check["ok"] for check in checks), checks)

	def test_a_failure_is_reported_not_raised(self):
		if not frappe.conf.get("osduo_demo_gen_enabled"):
			self.skipTest("requires an authorized ERPNext site")
		jobs.install_job(country="XX", size="small", seed=1, force=True)
		live = jobs.get_live()
		self.assertEqual(live.get("status"), "failed")
		self.assertIn("XX", live.get("error") or "")
