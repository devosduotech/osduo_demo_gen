"""Validate user configuration and resolve optional dependencies before planning."""

import json
from copy import deepcopy

CORE = ("selling", "buying", "accounting", "stock")
SCENARIO_MODULES = {
	"crm": "crm", "manufacturing": "manufacturing", "quality": "quality",
	"projects": "projects", "retail": "stock", "pos": "pos", "procurement": "buying", "service": "selling",
	"assets": "assets", "stock_control": "stock", "subcontract": "manufacturing",
}
DEPENDENCIES = {"quality": ("manufacturing",), "pos": ("stock", "accounting")}
LIMITS = {
	"months": (1, 24), "customers": (2, 200), "suppliers": (1, 60), "items": (1, 300),
	"sales_invoices": (20, 4000), "purchase_invoices": (1, 1000),
	"warehouses": (1, 12), "projects": (1, 20),
}


class ConfigurationError(ValueError):
	pass


def decode_dataset(value):
	if isinstance(value, str):
		try:
			return json.loads(value)
		except ValueError as e:
			raise ConfigurationError("Dataset configuration must be a JSON object.") from e
	return value


def selection(pack, modules=None, scenarios=None):
	specs = pack.get("scenarios", {})
	offered = set(CORE) | {SCENARIO_MODULES[scenario] for scenario in specs}
	for label, override, choices in (("modules", modules, offered), ("scenarios", scenarios, specs)):
		if override is not None and (
			not isinstance(override, list) or any(not isinstance(key, str) or key not in choices for key in override)
		):
			raise ConfigurationError(f"{label} must be a list chosen from: {', '.join(sorted(choices))}")
	requested = set(modules) if modules is not None else offered
	enabled = set(scenarios) if scenarios is not None else {
		key for key, module in SCENARIO_MODULES.items() if key in specs and module in requested
	}
	if {"quality", "subcontract"} & enabled:
		enabled.add("manufacturing")
	if "pos" in enabled:
		enabled.add("retail")
	selected = set(CORE) | {SCENARIO_MODULES[key] for key in enabled}
	for module in tuple(selected):
		selected.update(DEPENDENCIES.get(module, ()))
	return sorted(selected), sorted(enabled)


def configure(pack, size, options=None):
	"""Return a per-run pack and canonical options suitable for storing in the registry."""
	options = decode_dataset(options)
	if options is None:
		options = {}
	if not isinstance(options, dict) or set(options) - (LIMITS.keys() | {"modules", "scenarios", "reuse_company"}):
		raise ConfigurationError("Unknown dataset options; see the user guide.")
	reuse_company = options.get("reuse_company", False)
	if type(reuse_company) is not bool:
		raise ConfigurationError("reuse_company must be a boolean.")
	modules, scenarios = selection(pack, options.get("modules"), options.get("scenarios"))
	volumes = {k: options[k] for k in LIMITS if k in options}
	if volumes and size != "custom":
		raise ConfigurationError("Volume overrides require the custom dataset size.")
	for key, value in volumes.items():
		lo, hi = LIMITS[key]
		if type(value) is not int or not lo <= value <= hi:
			raise ConfigurationError(f"{key} must be an integer between {lo} and {hi}.")
	if "projects" in volumes and "projects" not in scenarios:
		raise ConfigurationError("Project count requires the projects scenario.")
	if size != "custom" and size not in pack["sizes"]:
		raise ConfigurationError(f"Unknown dataset size {size!r}.")

	effective = deepcopy(pack)
	effective["scenarios"] = {key: pack["scenarios"][key] for key in scenarios}
	if size == "custom":
		sizes = effective["sizes"]
		sizes[size] = {**sizes["small"], **{k: v for k, v in volumes.items() if k not in ("warehouses", "projects")}}
		if sizes[size]["customers"] < len(effective["channels"]):
			raise ConfigurationError("The customer count must cover the pack's sales channels.")
		warehouses = effective["company"]["warehouses"]
		if "warehouses" in volumes:
			requested = volumes["warehouses"]
			targets = effective["scenarios"].get("retail", [])
			if targets and not set(targets) <= set(warehouses[:requested]):
				raise ConfigurationError("Warehouse count excludes an outlet required by the retail scenario.")
			if "stock_control" in scenarios and requested < 2:
				raise ConfigurationError("Stock control requires at least two warehouses for its transfer.")
			effective["company"]["warehouses"] = (
				warehouses[:requested] + [f"Demo Satellite {i + 1}" for i in range(len(warehouses), requested)]
			)
		effective["project_count"] = volumes.get("projects", min(3, sizes[size]["customers"]))
		if "purchase_invoices" in volumes:
			effective["minimum_purchase_bills"] = volumes["purchase_invoices"]
	normalized = None
	if reuse_company or volumes or (modules, scenarios) != selection(pack):
		normalized = {**volumes, "modules": modules, "scenarios": scenarios}
		if reuse_company:
			normalized["reuse_company"] = True
	return effective, normalized
