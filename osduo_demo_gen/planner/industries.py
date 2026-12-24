"""Shared scenario generators used by the curated industry profiles."""

from datetime import timedelta

from osduo_demo_gen.planner import ref


def crm_masters(plan):
	scenario = plan.ctx.pack.get("scenarios", {}).get("crm")
	if not scenario:
		return
	customers = [step for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company"]
	for number, customer in enumerate(customers[:4], 1):
		plan.add(
			f"M:opportunity:{number}", "Opportunity", "demo_opportunity",
			{"party_type": "Customer", "party": ref(customer.key), "status": "Open", "title": scenario},
			posting_date=plan.ctx.start_date,
		)
	lead = plan.add(
		"M:lead:lost", "Lead", "demo_lead",
		{"name": "Fictional prospect", "company_name": f"Demo {plan.ctx.pack['title']} Prospect"},
	)
	plan.add(
		"M:opportunity:lost", "Opportunity", "demo_opportunity",
		{"party_type": "Lead", "party": ref(lead), "status": "Lost", "title": scenario},
		posting_date=plan.ctx.start_date,
	)
	plan.add("M:crm:sales-activity", "Event", "demo_sales_activity", {
		"lead": ref(lead), "subject": f"Discovery call: {scenario}",
	}, posting_date=plan.ctx.start_date)


def project_masters(plan):
	stages = plan.ctx.pack.get("scenarios", {}).get("projects")
	if not stages:
		return
	ctx = plan.ctx
	count = ctx.pack.get("project_count", {"small": 2, "medium": 4, "large": 8}.get(ctx.size_name, 2))
	customers = [step for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company"]
	template_tasks = []
	span = (ctx.end_date - ctx.start_date).days
	for index, label in enumerate(stages):
		start = span * index // len(stages)
		end = span * (index + 1) // len(stages)
		key = plan.add(f"M:project-template:task:{index + 1}", "Task", "demo_template_task", {
			"title": label, "start": start, "duration": end - start,
			"previous": template_tasks[-1] if template_tasks else None,
			"milestone": index == len(stages) - 1,
		})
		template_tasks.append(ref(key))
	template = plan.add("M:project-template", "Project Template", "demo_project_template",
		{"title": ctx.pack["title"], "tasks": template_tasks})
	for number in range(count):
		customer = customers[number % len(customers)].key
		center = plan.add(f"M:project:{number + 1}:cost-center", "Cost Center", "demo_project_cost_center",
			{"label": f"Demo Project {number + 1:02}"})
		project = plan.add(
			f"M:project:{number + 1}", "Project", "demo_project",
			{"customer": ref(customer), "title": ctx.pack["title"], "number": number + 1, "start": ctx.start_date,
			 "end": ctx.end_date, "template": ref(template), "cost_center": ref(center)},
		)
		previous = None
		for index, task in enumerate(template_tasks):
			previous = plan.add(
				f"{project}:task:{index + 1}", "Task", "demo_task",
				{"project": ref(project), "template_task": task,
				 "previous": ref(previous) if previous else None,
				 "status": "Completed" if number == 0 or index == 0 else "Overdue" if number == 1 else "Open"},
			)


def industry_events(plan, timeline):
	from osduo_demo_gen.planner.transactions import Event

	ctx = plan.ctx
	scenarios = ctx.pack.get("scenarios", {})

	def add(when, stage, key, doctype, builder, params):
		timeline.add(Event(when, stage, key, doctype, builder, params))
		return key

	if scenarios.get("manufacturing"):
		manufacturing(plan, add, scenarios["manufacturing"], scenarios.get("quality"))
	if scenarios.get("retail"):
		retail(plan, add, scenarios["retail"])
	if scenarios.get("projects"):
		project_procurement(plan, add)
	if scenarios.get("procurement"):
		purchasing_bid(plan, add)
	if scenarios.get("assets"):
		workshop_asset(plan, add)
		maintenance_cycle(plan, add)
	if scenarios.get("stock_control"):
		stock_control(plan, add)
	if scenarios.get("service"):
		service(plan, add, scenarios["service"])
	if "M:opportunity:conversion" in plan.keys:
		converted_sale(plan, add)


def scenario_item(plan, key, label, hsn, tax, cost, *, stock=True, manufacturing=False, batch=False,
	serial=False, asset_category=None, inspect_purchase=False, inspect_delivery=False, subcontracted=False):
	group = plan.ctx.pack["catalog"]["item_groups"][0]
	return plan.add(
		f"M:scenario-item:{key}", "Item", "item",
		{"code": f"DG-{plan.ctx.pack['id'].upper()}-{key}", "name": label, "uom": "Nos",
		 "group": ref(f"M:item_group:{group}"), "family": "scenario", "is_stock": stock, "cost": cost,
		 "manufacturing": manufacturing, "batch": batch, "create_batch": False, "serial": serial,
		 "inspect_purchase": inspect_purchase, "inspect_delivery": inspect_delivery,
		 "subcontracted": subcontracted,
		 "suppliers": [], "hsn": str(hsn), "gst_rate": tax, "asset_category": asset_category},
	)


def manufacturing(plan, add, spec, inspection):
	ctx = plan.ctx
	warehouses = ctx.pack["company"]["warehouses"]
	source, wip, finished = warehouses[0], warehouses[min(1, len(warehouses) - 1)], warehouses[-1]
	output = ctx.pack["catalog"]["families"][0]
	shelf_life = spec.get("shelf_life_days")
	products = []
	for index, (name, hsn, tax, cost, qty) in enumerate(spec["materials"], 1):
		material = scenario_item(plan, f"RM{index}", name, hsn, tax, cost, manufacturing=True,
			batch=bool(shelf_life), inspect_purchase=bool(inspection) and index == 1)
		products.append({"item": ref(material), "qty": qty, "rate": cost})
	product = scenario_item(
		plan, "FG", spec["product"], output["hsn"], output["gst_rate"],
		sum(row["qty"] * row["rate"] for row in products), manufacturing=True, batch=bool(shelf_life),
		inspect_delivery=bool(inspection),
		subcontracted=bool(ctx.pack["scenarios"].get("subcontract")),
	)
	template = None
	parameter = None
	if inspection:
		parameter = plan.add("M:quality:parameter", "Quality Inspection Parameter", "demo_quality_parameter", {"label": inspection})
		template = plan.add("M:quality:template", "Quality Inspection Template", "demo_quality_template",
			{"label": inspection, "parameter": ref(parameter)})
	prepared = scenario_item(
		plan, "WIP", f"{spec['product']} — prepared input", output["hsn"], output["gst_rate"],
		sum(row["qty"] * row["rate"] for row in products), manufacturing=True,
	)
	intermediate_bom = plan.add(
		"M:recipe:intermediate", "BOM", "demo_bom", {"item": ref(prepared), "materials": products},
	)
	operations = []
	for index, label in enumerate((f"Finish {spec['product']}", f"Pack {spec['product']}"), 1):
		station = plan.add(f"M:workstation:{index}", "Workstation", "demo_workstation", {"label": label})
		operation = plan.add(f"M:operation:{index}", "Operation", "demo_operation",
			{"label": label, "workstation": ref(station)})
		operations.append({"operation": ref(operation), "workstation": ref(station), "minutes": 2 + index})
	routing = plan.add("M:recipe:routing", "Routing", "demo_routing",
		{"label": spec["product"], "operations": operations})
	scrap = None
	if ctx.pack["scenarios"].get("subcontract"):
		scrap = scenario_item(plan, "OFFCUT", "Recoverable steel offcut", "72044900", 18, 20)
	# Parent consumes the stocked intermediate; its child BOM remains visible in ERPNext's explosion.
	bom = plan.add("M:recipe:final", "BOM", "demo_bom", {
		"item": ref(product), "routing": ref(routing), "scrap": ref(scrap) if scrap else None,
		"materials": [{"item": ref(prepared), "qty": 1, "bom": ref(intermediate_bom)}],
	})
	count = min(8, max(4, ctx.size["months"] // 2))
	supplier = next(step.key for step in plan.docs if step.doctype == "Supplier")
	rng = ctx.rng("manufacturing")
	for i in range(count):
		prefix = f"T:production:{i + 1}"
		span = (ctx.end_date - ctx.start_date).days
		day = ctx.start_date + timedelta(days=span * (i + 1) // (count + 1))
		delivery = min(ctx.end_date, day + timedelta(days=2))
		qty = rng.randint(8, 25)
		materials = [{**row, "qty": row["qty"] * qty} for row in products]
		po = add(
			day, "purchase_order", prefix + ":order", "Purchase Order", "purchase_order",
			{"supplier": ref(supplier), "schedule_date": delivery, "warehouse": source, "lines": materials},
		)
		raw_batches = []
		if shelf_life:
			for index, row in enumerate(products, 1):
				batch_key = add(delivery, "purchase_order", f"{prefix}:lot:{index}", "Batch", "demo_batch",
					{"item": row["item"], "number": i + 1, "expiry": delivery + timedelta(days=shelf_life + 10)})
				raw_batches.append({"item": row["item"], "batch": ref(batch_key)})
		receipt = add(delivery, "purchase_receipt", prefix + ":receipt", "Purchase Receipt", "purchase_receipt",
			{"purchase_order": ref(po), "batches": raw_batches})
		if ctx.pack["scenarios"].get("subcontract") and i == 0:
			subcontracting(plan, add, products, product, source, supplier)
		if template:
			add(delivery, "quality", prefix + ":incoming", "Quality Inspection", "demo_quality",
				{"template": ref(template), "item": products[0]["item"], "receipt": ref(receipt),
				 "parameter": ref(parameter), "type": "Incoming", "reference": "Purchase Receipt",
				 "batch": raw_batches[0]["batch"] if raw_batches else None, "accepted": True})
		add(delivery, "purchase_invoice", prefix + ":bill", "Purchase Invoice", "purchase_invoice",
			{"purchase_receipt": ref(receipt), "bill_no": f"DEMO-MFG-{i + 1:03}"})
		production = add(delivery, "production", prefix + ":plan", "Production Plan", "demo_production_plan",
			{"items": [
				{"item": ref(prepared), "bom": ref(intermediate_bom), "qty": qty, "warehouse": source},
				{"item": ref(product), "bom": ref(bom), "qty": qty, "warehouse": finished},
			]})
		intermediate = add(delivery, "production", prefix + ":prepare", "Work Order", "demo_work_order",
			{"bom": ref(intermediate_bom), "item": ref(prepared), "receipt": ref(receipt), "qty": qty,
			 "source": source, "wip": source, "finished": source, "transfer": False, "production_plan": ref(production)})
		intermediate_entry = add(delivery, "production", prefix + ":intermediate", "Stock Entry", "demo_manufacture",
			{"order": ref(intermediate), "purpose": "Manufacture", "qty": qty, "raw_batches": raw_batches})
		order = add(
			delivery, "production", prefix + ":work", "Work Order", "demo_work_order",
			{"bom": ref(bom), "item": ref(product), "receipt": ref(intermediate_entry), "qty": qty, "source": source,
			 "wip": wip, "finished": finished, "transfer": wip != source, "production_plan": ref(production),
			 "scrap_warehouse": source if scrap else None},
		)
		if i == count - 1:
			continue  # the latest order remains open, with its raw material in Stores
		transfer = None
		if wip != source:
			transfer = add(delivery, "production", prefix + ":transfer", "Stock Entry", "demo_manufacture",
				{"order": ref(order), "purpose": "Material Transfer for Manufacture", "qty": qty})
		if i == count - 2 and transfer:
			continue  # components are staged, and the operation cards remain open
		cards = []
		for index, operation in enumerate(operations):
			card = add(delivery, "production", f"{prefix}:operation:{index + 1}", "Job Card", "demo_complete_job_card",
				{"order": ref(order), "operation": operation["operation"], "qty": qty, "offset": 60 + 120 * index,
				 "minutes": qty * operation["minutes"], "transfer": ref(transfer) if transfer else None})
			cards.append(ref(card))
		batch = None
		if shelf_life:
			batch = add(delivery, "production", prefix + ":batch", "Batch", "demo_batch",
				{"item": ref(product), "number": i + 1, "expiry": delivery + timedelta(days=shelf_life)})
		entry = add(delivery, "production", prefix + ":build", "Stock Entry", "demo_manufacture",
			{"order": ref(order), "purpose": "Manufacture", "qty": qty,
			 "transfer": ref(transfer) if transfer else None, "batch": ref(batch) if batch else None, "cards": cards})
		if template:
			add(delivery, "quality", prefix + ":inspection", "Quality Inspection", "demo_quality",
				{"template": ref(template), "item": ref(product), "receipt": ref(entry), "parameter": ref(parameter),
				 "type": "In Process", "reference": "Stock Entry",
				 "batch": ref(batch) if batch else None, "accepted": i % 3 != 1})
		if batch and i % 3 != 1:
			customer = next(step.key for step in plan.docs if step.doctype == "Customer")
			sale = add(min(ctx.end_date, delivery + timedelta(days=1)), "sales_invoice", prefix + ":batch-sale",
				"Sales Invoice", "demo_batch_sale", {"entry": ref(entry), "batch": ref(batch),
					"warehouse": finished, "customer": ref(customer), "item": ref(product),
					"rate": output["price_range"][1]})
			if template:
				add(min(ctx.end_date, delivery + timedelta(days=1)), "quality", prefix + ":outgoing",
					"Quality Inspection", "demo_quality",
					{"template": ref(template), "item": ref(product), "receipt": ref(sale),
					 "parameter": ref(parameter), "type": "Outgoing", "reference": "Sales Invoice",
					 "batch": ref(batch), "accepted": True})


def subcontracting(plan, add, products, product, source, supplier):
	"""Native subcontracting order, material supply, receipt and BOM process loss."""
	ctx = plan.ctx
	day = ctx.end_date - timedelta(days=5)
	warehouse = plan.add("M:subcontract:warehouse", "Warehouse", "demo_subcontract_warehouse",
		{"label": "Subcontractor Floor"})
	loss_bom = plan.add("M:subcontract:bom", "BOM", "demo_bom", {
		"item": ref(product), "process_loss": 10,
		"materials": [{**products[0], "qty": 10 * products[0]["qty"]}],
	})
	raw = products[0]
	service_item = scenario_item(plan, "COATING", "Contract coating service", "998873", 18, 1200, stock=False)
	raw_po = add(day, "purchase_order", "T:subcontract:raw-po", "Purchase Order", "purchase_order", {
		"supplier": ref(supplier), "schedule_date": day, "warehouse": source,
		"lines": [{"item": raw["item"], "qty": 12 * raw["qty"], "rate": raw["rate"]}],
	})
	raw_receipt = add(day, "purchase_receipt", "T:subcontract:raw-receipt", "Purchase Receipt",
		"purchase_receipt", {"purchase_order": ref(raw_po)})
	po = add(day, "purchase_order", "T:subcontract:po", "Purchase Order", "demo_subcontract_po", {
		"supplier": ref(supplier), "schedule_date": day, "warehouse": source,
		"supplier_warehouse": ref(warehouse), "bom": ref(loss_bom),
		"item": ref(service_item), "finished_item": ref(product), "qty": 12, "rate": 1200,
	})
	order = add(day, "purchase_order", "T:subcontract:order", "Subcontracting Order",
		"demo_subcontract_order", {"purchase_order": ref(po)})
	send = add(day, "logistics", "T:subcontract:send", "Stock Entry", "demo_subcontract_send", {
		"order": ref(order), "receipt": ref(raw_receipt),
	})
	add(day + timedelta(days=2), "purchase_receipt", "T:subcontract:receipt",
		"Subcontracting Receipt", "demo_subcontract_receipt",
		{"order": ref(order), "send": ref(send), "warehouse": source})


def retail(plan, add, outlets):
	from osduo_demo_gen.planner.transactions import mode_name, payment_method, planned_mode_names, with_tax

	ctx = plan.ctx
	native_pos = ctx.pack["scenarios"].get("pos")
	modes = ["Cash", "Credit Card"]
	if native_pos and "UPI" in ctx.locale.counter_modes:
		banking = ctx.pack["banking"]
		upi = mode_name(banking, "UPI", "collection", ctx.locale.counter_modes)
		if upi in planned_mode_names(banking, ctx.locale.counter_modes):
			modes.append(upi)
	item = next(step for step in plan.docs if step.doctype == "Item" and step.params.get("family") != "supplies")
	supplier = item.params["suppliers"][0]
	prices = {
		step.params["list"]: step.params["rate"] for step in plan.docs
		if step.doctype == "Item Price" and step.params["item"] == ref(item.key)
	}
	customer = next(step.key for step in plan.docs if step.doctype == "Customer")
	promotion = None
	if native_pos:
		promotion = plan.add("M:pos:promotion", "Pricing Rule", "pos_pricing_rule",
			{"item": ref(item.key), "start": ctx.start_date, "end": ctx.end_date})
	for index, outlet in enumerate(outlets, 1):
		prefix = f"T:outlet:{index}"
		day = ctx.start_date + timedelta(days=index)
		order = add(day, "purchase_order", prefix + ":po", "Purchase Order", "purchase_order", {
			"supplier": supplier, "schedule_date": day,
			"lines": [{"item": ref(item.key), "qty": 30, "rate": prices["buying"]}],
		})
		receipt = add(day, "purchase_receipt", prefix + ":receipt", "Purchase Receipt", "purchase_receipt", {"purchase_order": ref(order)})
		transfer = add(day, "logistics", prefix + ":transfer", "Stock Entry", "demo_outlet_transfer",
			{"receipt": ref(receipt), "item": ref(item.key), "qty": 20, "destination": outlet})
		add(day, "purchase_invoice", prefix + ":bill", "Purchase Invoice", "purchase_invoice",
			{"purchase_receipt": ref(receipt), "bill_no": f"DEMO-OUTLET-{index:03}"})
		if native_pos:
			profile = plan.add(f"M:pos:{index}", "POS Profile", "pos_profile",
				{"outlet": outlet, "customer": ref(customer), "modes": modes})
			opening = add(day, "pos", f"{prefix}:opening", "POS Opening Entry", "pos_opening",
				{"profile": ref(profile), "replenishment": ref(transfer), "modes": modes})
			invoices = []
			for i, mode in enumerate(modes, 1):
				invoice = add(day, "pos", f"{prefix}:pos:{i}", "POS Invoice", "pos_invoice", {
					"opening": ref(opening), "profile": ref(profile), "customer": ref(customer), "outlet": outlet,
					"item": ref(item.key), "qty": i + 1, "rate": prices["selling"], "mode": mode,
					"promotion": ref(promotion),
				})
				invoices.append(ref(invoice))
			credit_note = add(day, "pos", f"{prefix}:return", "POS Invoice", "pos_return",
				{"original": invoices[0], "opening": ref(opening)})
			invoices.append(ref(credit_note))
			closing = add(day, "pos", f"{prefix}:closing", "POS Closing Entry", "pos_closing",
				{"opening": ref(opening), "invoices": invoices})
			add(day, "pos", f"{prefix}:consolidation", "POS Closing Entry", "pos_consolidate",
				{"closing": ref(closing)})
			continue
		for i in range(3):
			when = min(ctx.end_date, day + timedelta(days=i + 1))
			qty = 2 + i
			invoice = add(when, "sales_invoice", f"{prefix}:sale:{i + 1}", "Sales Invoice", "counter_sales_invoice", {
				"customer": ref(customer), "warehouse": outlet, "replenishment": ref(transfer), "credit_days": 0,
				"lines": [{"item": ref(item.key), "qty": qty, "rate": prices["selling"]}],
			})
			amount = qty * prices["selling"]
			if ctx.sales_tax and not ctx.locale.prices_include_tax:
				amount = with_tax(amount, ctx.locale.item_tax_rate(item.params))
			# Separate the outlet payments from the trading cash sweeps by
			# routing this small set to the main, simulated bank ledger.
			method = payment_method(ctx, "customer", amount, when)
			add(when, "customer_payment", f"{prefix}:receipt:{i + 1}", "Payment Entry", "receive_payment",
				{"invoice": ref(invoice), **method})


def project_procurement(plan, add):
	ctx = plan.ctx
	project_docs = [step for step in plan.docs if step.doctype == "Project"]
	warehouse = ctx.pack["company"]["warehouses"][-1]
	items = [step for step in plan.docs if step.doctype == "Item" and step.params.get("family") not in ("supplies", "scenario")]
	prices = {step.params["item"]["$ref"]: step.params["rate"] for step in plan.docs
		if step.doctype == "Item Price" and step.params["list"] == "buying"}
	for index, project in enumerate(project_docs, 1):
		item = items[(index - 1) % len(items)]
		day = ctx.start_date + (ctx.end_date - ctx.start_date) * index // (len(project_docs) + 1)
		prefix = f"T:project:{index}"
		task = f"{project.key}:task:1"
		add(day, "quality", prefix + ":timesheet", "Timesheet", "demo_timesheet",
			{"project": ref(project.key), "task": ref(task), "hours": 2 + index % 3, "rate": 950 + 50 * index})
		order = add(day, "purchase_order", prefix + ":po", "Purchase Order", "purchase_order", {
			"project": ref(project.key), "supplier": item.params["suppliers"][0], "schedule_date": day, "warehouse": warehouse,
			"lines": [{"item": ref(item.key), "qty": 10, "rate": prices[item.key]}],
		})
		receipt = add(day, "purchase_receipt", prefix + ":receipt", "Purchase Receipt", "purchase_receipt", {"purchase_order": ref(order)})
		add(day, "purchase_invoice", prefix + ":bill", "Purchase Invoice", "purchase_invoice",
			{"purchase_receipt": ref(receipt), "bill_no": f"DEMO-PROJECT-{index:03}"})
		add(day, "logistics", prefix + ":issue", "Stock Entry", "demo_project_issue",
			{"receipt": ref(receipt), "item": ref(item.key), "qty": 8, "project": ref(project.key), "warehouse": warehouse})
		add(day + timedelta(days=2), "quality", prefix + ":expense", "Journal Entry", "demo_project_expense",
			{"project": ref(project.key), "amount": 2400 + 300 * index})


def purchasing_bid(plan, add):
	ctx = plan.ctx
	item = next(step for step in plan.docs if step.doctype == "Item" and step.params.get("family") not in ("supplies", "scenario"))
	suppliers = [step.key for step in plan.docs if step.doctype == "Supplier"][:2]
	rate = next(step.params["rate"] for step in plan.docs if step.doctype == "Item Price"
		and step.params["list"] == "buying" and step.params["item"] == ref(item.key))
	day = ctx.start_date + timedelta(days=8)
	lines = [{"item": ref(item.key), "qty": 12, "rate": rate}]
	rfq = add(day, "purchase_order", "T:bid:rfq", "Request for Quotation", "demo_rfq",
		{"suppliers": [ref(key) for key in suppliers], "lines": lines})
	quotes = []
	for index, supplier in enumerate(suppliers):
		name = add(day, "purchase_order", f"T:bid:quote:{index + 1}", "Supplier Quotation", "demo_supplier_quote",
			{"rfq": ref(rfq), "supplier": ref(supplier), "rate": rate * (1 + 0.1 * index)})
		quotes.append(ref(name))
	order = add(day, "purchase_order", "T:bid:order", "Purchase Order", "demo_award_bid",
		{"supplier_quotation": quotes[0], "competing_quotes": quotes[1:]})
	first = add(day + timedelta(days=5), "purchase_receipt", "T:bid:first", "Purchase Receipt", "purchase_receipt",
		{"purchase_order": ref(order), "quantity": 6})
	second = add(day + timedelta(days=9), "purchase_receipt", "T:bid:second", "Purchase Receipt", "purchase_receipt",
		{"purchase_order": ref(order), "earlier_receipt": ref(first)})
	add(day + timedelta(days=10), "purchase_receipt", "T:bid:return", "Purchase Receipt", "demo_purchase_return",
		{"against": ref(second)})
	add(day + timedelta(days=6), "purchase_invoice", "T:bid:bill", "Purchase Invoice", "purchase_invoice",
		{"purchase_receipt": ref(first), "bill_no": "DEMO-RFQ-FIRST"})


def converted_sale(plan, add):
	day = plan.ctx.end_date - timedelta(days=2)
	customer = next(step for step in plan.docs if step.doctype == "Customer" and step.params.get("lead"))
	price = next(step for step in plan.docs if step.doctype == "Item Price" and step.params["list"] == "selling")
	quote = add(day, "quotation", "T:crm:quote", "Quotation", "quotation", {
		"customer": ref(customer.key), "opportunity": ref("M:opportunity:conversion"),
		"lines": [{"item": price.params["item"], "qty": 2, "rate": price.params["rate"]}],
	})
	add(day, "sales_order", "T:crm:order", "Sales Order", "sales_order", {
		"quotation": ref(quote), "delivery_date": plan.ctx.end_date + timedelta(days=7),
	})


def workshop_asset(plan, add):
	ctx = plan.ctx
	category = plan.add("M:assets:category", "Asset Category", "demo_asset_category", {})
	receiving = plan.add("M:assets:location:receiving", "Location", "demo_asset_location", {"label": "Receiving"})
	workshop = plan.add("M:assets:location:workshop", "Location", "demo_asset_location", {"label": "Workshop"})
	item = scenario_item(plan, "TEST-BENCH", "Fictional workshop test bench", "90318000", 18, 28000,
		stock=False, asset_category=ref(category))
	supplier = next(step.key for step in plan.docs if step.doctype == "Supplier")
	date = ctx.start_date + timedelta(days=2)
	receipt = add(date, "purchase_receipt", "T:asset:receipt", "Purchase Receipt", "demo_asset_receipt",
		{"item": ref(item), "supplier": ref(supplier), "location": ref(receiving), "rate": 28000})
	first_posting = min(ctx.end_date, date + timedelta(days=21))
	asset = add(date, "logistics", "T:asset:capitalization", "Asset", "demo_asset_capitalize",
		{"receipt": ref(receipt), "item": ref(item), "first_depreciation": first_posting})
	add(date + timedelta(days=1), "purchase_invoice", "T:asset:bill", "Purchase Invoice", "purchase_invoice",
		{"purchase_receipt": ref(receipt), "bill_no": "DEMO-WORKSHOP-ASSET"})
	add(date + timedelta(days=3), "logistics", "T:asset:move", "Asset Movement", "demo_asset_move",
		{"asset": ref(asset), "source": ref(receiving), "target": ref(workshop)})
	add(first_posting, "quality", "T:asset:depreciation", "Journal Entry", "demo_asset_depreciation",
		{"asset": ref(asset)})


def maintenance_cycle(plan, add):
	"""Scheduled preventive visit and spare-part consumption after asset acquisition."""
	ctx = plan.ctx
	spec = ctx.pack["scenarios"].get("service") or {"name": "Preventive equipment service", "sac": "998719", "rate": 7800}
	day = ctx.start_date + timedelta(days=6)
	person = plan.add("M:maintenance:sales-person", "Sales Person", "demo_sales_person",
		{"name": f"{ctx.pack['title']} Field Engineer"})
	service_item = scenario_item(plan, "MAINT", f"{spec['name']} (visit)", spec["sac"], 18, 0, stock=False)
	spare = scenario_item(plan, "SPARE", "Fictional replacement spare kit", "84842000", 18, 1400)
	customer = next(step.key for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company")
	supplier = next(step.key for step in plan.docs if step.doctype == "Supplier")
	warehouse = ctx.pack["company"]["warehouses"][-1]
	po = add(day, "purchase_order", "T:maintenance:po", "Purchase Order", "purchase_order", {
		"supplier": ref(supplier), "schedule_date": day, "warehouse": warehouse,
		"lines": [{"item": ref(spare), "qty": 5, "rate": 1400}],
	})
	receipt = add(day, "purchase_receipt", "T:maintenance:receipt", "Purchase Receipt", "purchase_receipt",
		{"purchase_order": ref(po)})
	add(day, "purchase_invoice", "T:maintenance:bill", "Purchase Invoice", "purchase_invoice",
		{"purchase_receipt": ref(receipt), "bill_no": "DEMO-MAINT-SPARES"})
	schedule = add(day, "quality", "T:maintenance:schedule", "Maintenance Schedule", "demo_maintenance_schedule",
		{"customer": ref(customer), "item": ref(service_item), "person": ref(person),
		 "start": day, "end": min(ctx.end_date, day + timedelta(days=30))})
	visit = add(day + timedelta(days=2), "quality", "T:maintenance:visit", "Maintenance Visit",
		"demo_maintenance_visit", {"schedule": ref(schedule), "work": "Inspected pump and replaced worn seals."})
	add(day + timedelta(days=2), "quality", "T:maintenance:spare-issue", "Stock Entry",
		"demo_maintenance_issue", {"receipt": ref(receipt), "item": ref(spare), "qty": 1,
			"warehouse": warehouse, "visit": ref(visit)})


def stock_control(plan, add):
	"""Serial-controlled equipment, FEFO-ready batches, replenishment and reconciliation."""
	ctx = plan.ctx
	serials = [f"DG-{ctx.pack['id'].upper()}-{i:04}" for i in range(1, 4)]
	item = scenario_item(plan, "SERIAL", "Fictional field controller", "90318000", 18, 6400, serial=True)
	for index, number in enumerate(serials, 1):
		plan.add(f"M:stock:serial:{index}", "Serial No", "demo_serial_no", {"item": ref(item), "number": number})
	supplier = next(step.key for step in plan.docs if step.doctype == "Supplier")
	customer = next(step.key for step in plan.docs if step.doctype == "Customer")
	warehouses = ctx.pack["company"]["warehouses"]
	source, destination = warehouses[0], warehouses[-1]
	day = ctx.start_date + timedelta(days=5)
	po = add(day, "purchase_order", "T:stock:po", "Purchase Order", "purchase_order", {
		"supplier": ref(supplier), "schedule_date": day, "warehouse": source,
		"lines": [{"item": ref(item), "qty": 3, "rate": 6400}],
	})
	receipt = add(day, "purchase_receipt", "T:stock:receipt", "Purchase Receipt", "demo_serial_receipt",
		{"purchase_order": ref(po), "serials": serials, "warehouse": source})
	add(day, "purchase_invoice", "T:stock:bill", "Purchase Invoice", "purchase_invoice",
		{"purchase_receipt": ref(receipt), "bill_no": "DEMO-SERIAL-RECEIPT"})
	add(day + timedelta(days=1), "logistics", "T:stock:transfer", "Stock Entry", "demo_serial_transfer",
		{"item": ref(item), "serial": serials[0], "source": source, "target": destination})
	add(day + timedelta(days=2), "sales_invoice", "T:stock:sale", "Sales Invoice", "demo_serial_sale",
		{"item": ref(item), "serial": serials[1], "warehouse": source, "customer": ref(customer), "rate": 9800})
	replenish = add(day + timedelta(days=3), "purchase_order", "T:stock:replenish", "Material Request",
		"demo_replenishment", {"item": ref(item), "qty": 4, "warehouse": source, "rate": 6400,
			"supplier": ref(supplier), "schedule_date": day + timedelta(days=8)})
	add(day + timedelta(days=4), "purchase_order", "T:stock:replenish-order", "Purchase Order",
		"demo_replenishment_order", {"request": ref(replenish), "supplier": ref(supplier)})
	recon_item = scenario_item(plan, "RECON", "Fictional counted consumable", "73181500", 18, 240)
	recon_po = add(day, "purchase_order", "T:stock:recon-po", "Purchase Order", "purchase_order", {
		"supplier": ref(supplier), "schedule_date": day, "warehouse": source,
		"lines": [{"item": ref(recon_item), "qty": 10, "rate": 240}],
	})
	recon_receipt = add(day, "purchase_receipt", "T:stock:recon-receipt", "Purchase Receipt", "purchase_receipt",
		{"purchase_order": ref(recon_po)})
	add(day + timedelta(days=4), "quality", "T:stock:reconciliation", "Stock Reconciliation",
		"demo_stock_reconciliation", {"receipt": ref(recon_receipt), "item": ref(recon_item),
			"warehouse": source, "qty": 12, "rate": 240})


def service(plan, add, spec):
	ctx = plan.ctx
	item = scenario_item(plan, "SERVICE", spec["name"], spec["sac"], 18, 0, stock=False)
	sales = [(step.params["customer"], ref(step.key)) for step in plan.docs if step.doctype == "Project"]
	if not sales:
		sales = [(ref(step.key), None) for step in plan.docs
			if step.doctype == "Customer" and step.params["type"] == "Company"][:3]
	contract = spec.get("subcontract") if any(project for _, project in sales) else None
	if contract:
		contract_item = scenario_item(plan, "PROJECT-CONTRACT", contract["name"], contract["sac"], 18, 0, stock=False)
		contractor = next(step.key for step in reversed(plan.docs) if step.doctype == "Supplier")
	for index, (customer, project_ref) in enumerate(sales, 1):
		prefix = f"T:service:{index}"
		day = ctx.start_date + (ctx.end_date - ctx.start_date) * index // (len(sales) + 1)
		lines = [{"item": ref(item), "qty": 1, "rate": spec["rate"]}]
		quote = add(day, "quotation", prefix + ":quote", "Quotation", "quotation",
			{"customer": customer, "lines": lines, "project": project_ref})
		order = add(day, "sales_order", prefix + ":order", "Sales Order", "sales_order",
			{"quotation": ref(quote), "project": project_ref, "delivery_date": day})
		subcontract_bill = None
		if contract and project_ref:
			contract_date = max(ctx.start_date, day - timedelta(days=3))
			purchase = add(contract_date, "purchase_order", prefix + ":contract", "Purchase Order", "purchase_order",
				{"project": project_ref, "supplier": ref(contractor), "schedule_date": contract_date,
				 "lines": [{"item": ref(contract_item), "qty": contract["units"], "rate": contract["rate"]}]})
			bill = add(contract_date, "purchase_invoice", prefix + ":contract-bill",
				"Purchase Invoice", "purchase_invoice_from_order",
				{"purchase_order": ref(purchase), "bill_no": f"DEMO-SITE-CONTRACT-{index:03}"})
			subcontract_bill = ref(bill)
		invoice = add(day, "sales_invoice", prefix + ":invoice", "Sales Invoice", "demo_service_invoice",
			{"order": ref(order), "project": project_ref, "subcontract_bill": subcontract_bill})
		if spec.get("warranty"):
			add(day, "quality", prefix + ":warranty", "Warranty Claim", "demo_warranty",
				{"invoice": ref(invoice), "customer": customer, "label": spec["name"]})
