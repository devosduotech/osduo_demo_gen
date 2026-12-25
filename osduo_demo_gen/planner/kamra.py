"""Deterministic inventory, stays, and guest bills for the India hotel pack."""

from datetime import timedelta

from osduo_demo_gen.planner import ref

ROOM_TYPES = (
	("DLX", "Deluxe King", 6200, 2),
	("EXE", "Executive Twin", 7800, 2),
	("STE", "Terrace Suite", 12500, 3),
	("FAM", "Family Room", 9800, 4),
)

GUESTS = (
	("Ananya", "Krishnan"),
	("Rohan", "Mehta"),
	("Priya", "Nair"),
	("Vikram", "Rao"),
	("Meera", "Iyer"),
	("Arjun", "Kapoor"),
	("Kavya", "Menon"),
	("Siddharth", "Verma"),
	("Nandini", "Bose"),
	("Rahul", "Deshmukh"),
	("Ishita", "Sharma"),
	("Kabir", "Bansal"),
)


def plan_kamra(plan):
	ctx = plan.ctx
	rng = ctx.rng("kamra:hotel")
	property_name = "OSDuo Demo Palm Hotel"
	property_key = plan.add(
		"K:property",
		"Property",
		"kamra_property",
		{
			"property_name": property_name,
			"country": "India",
			"state": ctx.home_state,
			"currency": "INR",
			"business_date": str(ctx.end_date),
			"email": "reservations@palm-hotel.example",
			"booking_engine_enabled": 0,
			"mcp_enabled": 0,
			"security_deposit_amount": 0,
		},
	)
	property_ref = ref(property_key)
	rooms = []
	rooms_per_type = {"medium": 6, "large": 9}.get(ctx.size_name, 3)
	for floor, (code, name, price, capacity) in enumerate(ROOM_TYPES, 1):
		room_type = plan.add(
			f"K:room_type:{code}",
			"Room Type",
			"kamra_insert",
			{
				"property": property_ref,
				"room_type_code": code,
				"room_type_name": name,
				"base_price": price,
				"base_occupancy": 2,
				"adults_capacity": capacity,
			},
		)
		plan.add(
			f"K:floor:{floor}",
			"Floor",
			"kamra_insert",
			{
				"property": property_ref,
				"floor_name": str(floor),
				"sort_order": floor,
			},
		)
		for index in range(1, rooms_per_type + 1):
			number = f"{floor}{index:02d}"
			room = plan.add(
				f"K:room:{number}",
				"Room",
				"kamra_insert",
				{
					"property": property_ref,
					"room_number": number,
					"room_type": ref(room_type),
					"floor": str(floor),
					"housekeeping_status": "Clean",
				},
			)
			rooms.append((room, room_type))

	rate_plans = []
	for code, name, adjustment in (
		("FLEX", "Flexible Rate", 0),
		("ADV", "Advance Saver", -15),
		("CORP", "Corporate Rate", -10),
	):
		rate_plans.append(
			plan.add(
				f"K:rate_plan:{code}",
				"Rate Plan",
				"kamra_insert",
				{
					"property": property_ref,
					"code": code,
					"rate_plan_name": name,
					"modifier_type": "Percent",
					"modifier_value": adjustment,
					"is_default": int(code == "FLEX"),
				},
			)
		)

	guests = []
	for index in range(len(rooms)):
		batch, guest_index = divmod(index, len(GUESTS))
		first, last = GUESTS[guest_index]
		suffix = f" {batch + 1}" if batch else ""
		guests.append(
			plan.add(
				f"K:guest:{index + 1}",
				"Guest",
				"kamra_insert",
				{
					"first_name": first,
					"last_name": f"{last}{suffix}",
					"email": f"guest{index + 1}@palm-hotel.example",
				},
			)
		)

	rng.shuffle(rooms)
	stays = []
	for index, (room, room_type) in enumerate(rooms):
		nights = rng.randint(1, 4)
		check_in = ctx.start_date + timedelta(days=index % max(1, (ctx.end_date - ctx.start_date).days - 5))
		stays.append((room, room_type, check_in, check_in + timedelta(days=nights), "Checked Out"))
	for index, (room, room_type) in enumerate(rooms[: len(rooms) // 2]):
		if index % 2:
			check_in = ctx.end_date + timedelta(days=2 + index)
			stays.append((room, room_type, check_in, check_in + timedelta(days=2), "Confirmed"))
		else:
			stays.append(
				(
					room,
					room_type,
					ctx.end_date - timedelta(days=1),
					ctx.end_date + timedelta(days=2),
					"Checked In",
				)
			)

	for index, (room, room_type, check_in, check_out, status) in enumerate(stays, 1):
		reservation = plan.add(
			f"K:reservation:{index}",
			"Reservation",
			"kamra_reservation",
			{
				"property": property_ref,
				"room": ref(room),
				"room_type": ref(room_type),
				"guest": ref(guests[(index - 1) % len(guests)]),
				"rate_plan": ref(rng.choice(rate_plans)),
				"check_in_date": str(check_in),
				"check_out_date": str(check_out),
				"status": status,
				"source": "Manual",
				"adults": 2,
			},
		)
		if status != "Confirmed":
			plan.add(
				f"K:folio:{index}",
				"Folio",
				"kamra_folio",
				{
					"reservation": ref(reservation),
					"business_date": str(ctx.end_date),
					"mode": rng.choice(("Cash", "Card", "UPI")),
				},
			)
