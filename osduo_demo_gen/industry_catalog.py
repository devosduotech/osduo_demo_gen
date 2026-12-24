"""Expand curated industry profiles into the existing validated pack schema."""

from functools import cache
from pathlib import Path

import yaml

SERIES = [
	"Amber", "Basalt", "Cedar", "Delta", "Elm", "Flint", "Grove", "Harbour",
	"Indigo", "Juniper", "Kite", "Linden", "Mica", "Nacre", "Opal", "Pine",
	"Quartz", "Ridge", "Slate", "Tamarind", "Umber", "Vale", "Willow", "Yarrow",
]


@cache
def profiles():
	with Path(__file__).with_name("packs").joinpath("industries.yml").open() as source:
		return yaml.safe_load(source)


def expand(pack_id):
	profile = profiles()[pack_id]
	families = []
	for index, (product, hsn, gst, min_price, max_price) in enumerate(profile["products"], 1):
		families.append({
			"id": f"{pack_id}-{index}",
			"code_prefix": f"DG-{''.join(word[:3].upper() for word in pack_id.split('_'))}-{index}",
			"group": profile["group"],
			"name_template": "{series} " + product + " ({edition})",
			"options": {"edition": profile["variants"]},
			"count": 1,
			"hsn": str(hsn),
			"gst_rate": gst,
			"price_range": [min_price, max_price],
			"cost_ratio": [0.55, 0.72],
			"reorder": {"min": 3, "max": 20},
		})
	channels = []
	counter_share = profile.get("counter_share", 0)
	if counter_share:
		channels.append({
			"id": "counter", "share": counter_share, "party_class": "b2c",
			"payment": {"immediate": 0.9, "net_15": 0.1},
			"flow": ["sales_invoice", "payment_entry"], "lines": [1, 4], "quantity": [1, 4],
		})
	channels.append({
		"id": "contract", "share": 1 - counter_share, "party_class": "b2b",
		"payment": {"net_30": 0.65, "net_45": 0.35},
		"flow": ["quotation", "sales_order", "delivery_note", "sales_invoice", "payment_entry"],
		"lines": [1, 4], "quantity": profile.get("contract_qty", [2, 12]),
	})
	pack = {
		"id": pack_id, "extends": "india_trading",
		"pack_version": 2,
		"title": profile["title"], "industry": profile["industry"],
		"company": {"industry_nouns": [profile["title"]], "warehouses": profile["warehouses"]},
		"parties": {
			"customer_nouns": profile["customers"], "supplier_nouns": profile["suppliers"],
			"walk_in_customer": bool(counter_share),
		},
		"channels": channels,
		"catalog": {"item_groups": [profile["group"]], "series": SERIES, "families": families},
		"scenarios": profile["scenarios"],
	}
	if counter_share:
		# Guarantee at least two channels at the small-volume acceptance boundary.
		pack["sizes"] = {"small": {"customers": 10}}
	return pack
