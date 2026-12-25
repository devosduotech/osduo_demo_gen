from collections import Counter
from datetime import date
from unittest import TestCase

from osduo_demo_gen.config import configure
from osduo_demo_gen.dates import date_range
from osduo_demo_gen.packs import load_pack
from osduo_demo_gen.planner import PlanContext, make_plan


class TestKamraPlan(TestCase):
	def test_kamra_is_an_additive_deterministic_extension(self):
		start, end = date_range(date(2026, 11, 8), 3)

		def build(kamra_enabled):
			pack, _ = configure(load_pack("hotel"), "custom")
			return make_plan(
				PlanContext(
					pack,
					"custom",
					17,
					pack["company"]["home_state"],
					start,
					end,
					kamra_enabled=kamra_enabled,
				)
			)

		legacy = build(False)
		extended = build(True)
		self.assertEqual(extended, build(True))
		self.assertEqual(extended[: len(legacy)], legacy)
		steps = extended[len(legacy) :]
		self.assertEqual(
			Counter(step.doctype for step in steps),
			{
				"Property": 1,
				"Floor": 4,
				"Room Type": 4,
				"Room": 12,
				"Rate Plan": 3,
				"Guest": 12,
				"Reservation": 18,
				"Folio": 15,
			},
		)
		stays = {step.key: step.params["status"] for step in steps if step.doctype == "Reservation"}
		billed = {step.params["reservation"]["$ref"] for step in steps if step.doctype == "Folio"}
		self.assertEqual(billed, {key for key, status in stays.items() if status != "Confirmed"})
