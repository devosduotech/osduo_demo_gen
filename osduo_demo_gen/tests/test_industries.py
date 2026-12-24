from datetime import date
from unittest import TestCase

from osduo_demo_gen.config import ConfigurationError, configure
from osduo_demo_gen.dates import date_range
from osduo_demo_gen.packs import list_packs, load_pack
from osduo_demo_gen.planner import PlanContext, make_plan


def plan(pack, seed=17, size="small"):
	start, end = date_range(date(2026, 8, 31), pack["sizes"][size]["months"])
	return make_plan(PlanContext(pack, size, seed, pack["company"]["home_state"], start, end))


class TestIndustryPlans(TestCase):
	def test_all_25_industries_plan_with_valid_dependencies(self):
		packs = [pack for pack in list_packs() if pack["country"] == "IN"]
		self.assertEqual(len(packs), 25)
		for info in packs:
			with self.subTest(pack=info["id"]):
				pack = load_pack(info["id"])
				documents = plan(pack)
				self.assertEqual(documents, plan(pack))
				keys = set()
				for step in documents:
					self.assertNotIn(step.key, keys)
					self.assertLessEqual(set(step.depends_on), keys)
					keys.add(step.key)
				self.assertIn("Sales Invoice", {step.doctype for step in documents})

	def test_industry_flows_use_distinct_document_chains(self):
		cases = {
			"engineering_manufacturing": {"demo_bom", "demo_work_order", "demo_manufacture", "demo_quality"},
			"spice_manufacturing": {"demo_batch", "demo_manufacture", "demo_quality"},
			"multi_outlet_retail": {"demo_outlet_transfer", "pos_invoice", "pos_return", "pos_consolidate", "pos_pricing_rule"},
			"metal_fabrication": {"demo_subcontract_order", "demo_subcontract_send", "demo_subcontract_receipt"},
			"civil_construction": {"demo_project", "demo_task", "demo_project_issue", "demo_service_invoice"},
			"hotel": {"demo_project", "demo_service_invoice"},
			"equipment_sales_and_service": {"demo_service_invoice", "demo_warranty"},
			"it_services": {"demo_task", "demo_service_invoice"},
		}
		for pack_id, required in cases.items():
			with self.subTest(pack=pack_id):
				self.assertLessEqual(required, {step.builder for step in plan(load_pack(pack_id))})

	def test_quality_resolves_manufacturing_and_configuration_is_repeatable(self):
		raw = load_pack("spice_manufacturing")
		pack, stored = configure(raw, "custom", {
			"months": 5, "items": 24, "customers": 12, "warehouses": 4,
			"modules": [], "scenarios": ["quality"],
		})
		self.assertEqual(set(pack["scenarios"]), {"quality", "manufacturing"})
		self.assertNotIn("crm", stored["modules"])
		self.assertEqual(configure(raw, "custom", stored)[0], pack)
		self.assertEqual(len(pack["company"]["warehouses"]), 4)
		docs = plan(pack, size="custom")
		self.assertEqual(sum(step.builder == "item" and step.params["family"] not in ("scenario", "supplies") for step in docs), 24)
		self.assertNotEqual(docs, plan(pack, seed=18, size="custom"))

	def test_rejects_unsupported_or_unsafe_options(self):
		pack = load_pack("multi_outlet_retail")
		for value in (
			{"months": True}, {"months": 25}, {"warehouses": 1}, {"projects": 2},
			{"currency": "USD"}, {"scenarios": ["quality"]}, {"modules": ["hrms"]},
			"not JSON",
		):
			with self.subTest(value=value), self.assertRaises(ConfigurationError):
				configure(pack, "custom", value)
		with self.assertRaises(ConfigurationError):
			configure(pack, "large", {"months": 1})

	def test_custom_buying_volume_is_a_minimum(self):
		pack, _ = configure(load_pack("furniture_store"), "custom", {"purchase_invoices": 70})
		docs = plan(pack, size="custom")
		self.assertGreaterEqual(sum(step.builder == "purchase_invoice" for step in docs), 70)

	def test_project_count_drives_cost_centres_and_milestones(self):
		pack, _ = configure(load_pack("solar_epc"), "custom", {"customers": 3, "projects": 5})
		docs = plan(pack, size="custom")
		for builder in ("demo_project", "demo_project_cost_center", "demo_service_invoice"):
			self.assertEqual(sum(step.builder == builder for step in docs), 5)
		for step in docs:
			if step.builder == "demo_service_invoice":
				self.assertIn(step.params["subcontract_bill"]["$ref"], step.depends_on)

	def test_serial_scenario_requires_distinct_transfer_warehouses(self):
		raw = load_pack("it_services")
		with self.assertRaises(ConfigurationError):
			configure(raw, "custom", {"warehouses": 1})
		for count in (2, 4):
			pack, _ = configure(raw, "custom", {"warehouses": count})
			docs = plan(pack, size="custom")
			transfer = next(step for step in docs if step.builder == "demo_serial_transfer")
			warehouses = pack["company"]["warehouses"]
			self.assertEqual((transfer.params["source"], transfer.params["target"]), (warehouses[0], warehouses[-1]))
