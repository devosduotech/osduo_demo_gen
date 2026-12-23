"""Shared scenario generators used by the curated industry profiles."""

from datetime import timedelta

from osduo_demo_gen.planner import ref


def crm_masters(plan):
	scenario = plan.ctx.pack.get("scenarios", {}).get("crm")
	if not scenario:
		return
	customers = [step for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company"]
	for number, customer in enumerate(customers[:4], 1):
		outcome = "Converted" if number == 1 else "Open"
		plan.add(
			f"M:opportunity:{number}", "Opportunity", "demo_opportunity",
			{"party_type": "Customer", "party": ref(customer.key), "status": outcome, "title": scenario},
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


def project_masters(plan):
	stages = plan.ctx.pack.get("scenarios", {}).get("projects")
	if not stages:
		return {}
	ctx = plan.ctx
	count = ctx.pack.get("project_count", {"small": 2, "medium": 4, "large": 8}.get(ctx.size_name, 2))
	customers = [step for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company"]
	by_customer = {}
	for number in range(count):
		customer = customers[number % len(customers)].key
		project = plan.add(
			f"M:project:{number + 1}", "Project", "demo_project",
			{"customer": ref(customer), "title": ctx.pack["title"], "number": number + 1, "start": ctx.start_date, "end": ctx.end_date},
		)
		by_customer.setdefault(customer, project)
		previous = None
		for index, stage in enumerate(stages):
			span = (ctx.end_date - ctx.start_date).days
			start = ctx.start_date + timedelta(days=span * index // len(stages))
			end = ctx.start_date + timedelta(days=span * (index + 1) // len(stages))
			previous = plan.add(
				f"{project}:task:{index + 1}", "Task", "demo_task",
				{"project": ref(project), "title": stage, "start": start, "end": end,
				 "previous": ref(previous) if previous else None,
				 "status": "Completed" if number == 0 or index == 0 else "Open"},
			)
	return by_customer


def industry_events(plan, timeline, projects):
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
	if scenarios.get("service"):
		service(plan, add, scenarios["service"], projects)


def scenario_item(plan, key, label, hsn, tax, cost, *, stock=True, manufacturing=False, batch=False):
	group = plan.ctx.pack["catalog"]["item_groups"][0]
	return plan.add(
		f"M:scenario-item:{key}", "Item", "item",
		{"code": f"DG-{plan.ctx.pack['id'].upper()}-{key}", "name": label, "uom": "Nos",
		 "group": ref(f"M:item_group:{group}"), "family": "scenario", "is_stock": stock, "cost": cost,
		 "manufacturing": manufacturing, "batch": batch, "create_batch": False,
		 "suppliers": [], "hsn": str(hsn), "gst_rate": tax},
	)


def manufacturing(plan, add, spec, inspection):
	ctx = plan.ctx
	warehouses = ctx.pack["company"]["warehouses"]
	source, wip, finished = warehouses[0], warehouses[min(1, len(warehouses) - 1)], warehouses[-1]
	output = ctx.pack["catalog"]["families"][0]
	shelf_life = spec.get("shelf_life_days")
	products = []
	for index, (name, hsn, tax, cost, qty) in enumerate(spec["materials"], 1):
		material = scenario_item(plan, f"RM{index}", name, hsn, tax, cost, manufacturing=True)
		products.append({"item": ref(material), "qty": qty, "rate": cost})
	product = scenario_item(
		plan, "FG", spec["product"], output["hsn"], output["gst_rate"],
		sum(row["qty"] * row["rate"] for row in products), manufacturing=True, batch=bool(shelf_life),
	)
	bom = plan.add("M:recipe:bom", "BOM", "demo_bom", {"item": ref(product), "materials": products})
	template = None
	parameter = None
	if inspection:
		parameter = plan.add("M:quality:parameter", "Quality Inspection Parameter", "demo_quality_parameter", {"label": inspection})
		template = plan.add("M:quality:template", "Quality Inspection Template", "demo_quality_template",
			{"label": inspection, "parameter": ref(parameter)})
	count = min(8, max(2, ctx.size["months"] // 2))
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
		receipt = add(delivery, "purchase_receipt", prefix + ":receipt", "Purchase Receipt", "purchase_receipt", {"purchase_order": ref(po)})
		add(delivery, "purchase_invoice", prefix + ":bill", "Purchase Invoice", "purchase_invoice",
			{"purchase_receipt": ref(receipt), "bill_no": f"DEMO-MFG-{i + 1:03}"})
		order = add(
			delivery, "production", prefix + ":work", "Work Order", "demo_work_order",
			{"bom": ref(bom), "item": ref(product), "receipt": ref(receipt), "qty": qty, "source": source,
			 "wip": wip, "finished": finished, "transfer": wip != source},
		)
		if i == count - 1:
			continue  # the latest order remains open, with its raw material in Stores
		transfer = None
		if wip != source:
			transfer = add(delivery, "production", prefix + ":transfer", "Stock Entry", "demo_manufacture",
				{"order": ref(order), "purpose": "Material Transfer for Manufacture", "qty": qty})
		batch = None
		if shelf_life:
			batch = add(delivery, "production", prefix + ":batch", "Batch", "demo_batch",
				{"item": ref(product), "number": i + 1, "expiry": delivery + timedelta(days=shelf_life)})
		entry = add(delivery, "production", prefix + ":build", "Stock Entry", "demo_manufacture",
			{"order": ref(order), "purpose": "Manufacture", "qty": qty,
			 "transfer": ref(transfer) if transfer else None, "batch": ref(batch) if batch else None})
		if template:
			add(delivery, "quality", prefix + ":inspection", "Quality Inspection", "demo_quality",
				{"template": ref(template), "item": ref(product), "receipt": ref(entry), "parameter": ref(parameter),
				 "batch": ref(batch) if batch else None, "accepted": i % 3 != 1})


def retail(plan, add, outlets):
	from osduo_demo_gen.planner.transactions import payment_method, with_tax

	ctx = plan.ctx
	item = next(step for step in plan.docs if step.doctype == "Item" and step.params.get("family") != "supplies")
	supplier = item.params["suppliers"][0]
	prices = {
		step.params["list"]: step.params["rate"] for step in plan.docs
		if step.doctype == "Item Price" and step.params["item"] == ref(item.key)
	}
	customer = next(step.key for step in plan.docs if step.doctype == "Customer")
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
		order = add(day, "purchase_order", prefix + ":po", "Purchase Order", "purchase_order", {
			"project": ref(project.key), "supplier": item.params["suppliers"][0], "schedule_date": day, "warehouse": warehouse,
			"lines": [{"item": ref(item.key), "qty": 10, "rate": prices[item.key]}],
		})
		receipt = add(day, "purchase_receipt", prefix + ":receipt", "Purchase Receipt", "purchase_receipt", {"purchase_order": ref(order)})
		add(day, "purchase_invoice", prefix + ":bill", "Purchase Invoice", "purchase_invoice",
			{"purchase_receipt": ref(receipt), "bill_no": f"DEMO-PROJECT-{index:03}"})
		add(day, "logistics", prefix + ":issue", "Stock Entry", "demo_project_issue",
			{"receipt": ref(receipt), "item": ref(item.key), "qty": 8, "project": ref(project.key), "warehouse": warehouse})


def service(plan, add, spec, projects):
	ctx = plan.ctx
	item = scenario_item(plan, "SERVICE", spec["name"], spec["sac"], 18, 0, stock=False)
	customers = [step for step in plan.docs if step.doctype == "Customer" and step.params["type"] == "Company"]
	for index, customer in enumerate(customers[:3], 1):
		prefix = f"T:service:{index}"
		day = ctx.start_date + (ctx.end_date - ctx.start_date) * index // 4
		project = projects.get(customer.key)
		project_ref = ref(project) if project else None
		lines = [{"item": ref(item), "qty": 1, "rate": spec["rate"]}]
		quote = add(day, "quotation", prefix + ":quote", "Quotation", "quotation",
			{"customer": ref(customer.key), "lines": lines, "project": project_ref})
		order = add(day, "sales_order", prefix + ":order", "Sales Order", "sales_order",
			{"quotation": ref(quote), "project": project_ref, "delivery_date": day})
		invoice = add(day, "sales_invoice", prefix + ":invoice", "Sales Invoice", "demo_service_invoice",
			{"order": ref(order), "project": project_ref})
		if spec.get("warranty"):
			add(day, "quality", prefix + ":warranty", "Warranty Claim", "demo_warranty",
				{"invoice": ref(invoice), "customer": ref(customer.key), "label": spec["name"]})
