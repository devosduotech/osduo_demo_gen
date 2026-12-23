"""Definite dates from Frappe's converters, which are typed as "maybe None".

frappe.utils.getdate and get_datetime return None only for an empty or zero date
("0000-00-00"). The demo's dates are never that, so these helpers return a definite
value and fail loudly if one ever is.
"""

import calendar
from datetime import date, datetime, timedelta


def date_range(end: date, months: int) -> tuple[date, date]:
	year, month = divmod(end.year * 12 + (end.month - 1) - months, 12)
	month += 1
	first = date(year, month, min(end.day, calendar.monthrange(year, month)[1]))
	return first + timedelta(days=1), end


def to_date(value) -> date:
	"""frappe.utils.getdate for a value known to be a date."""
	from frappe.utils import getdate

	result = getdate(value)
	if result is None:
		raise ValueError(f"not a date: {value!r}")
	return result


def to_datetime(value) -> datetime:
	"""frappe.utils.get_datetime for a value known to be a date and time."""
	from frappe.utils import get_datetime

	result = get_datetime(value)
	if result is None:
		raise ValueError(f"not a date and time: {value!r}")
	return result
