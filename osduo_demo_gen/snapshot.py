"""Read-only snapshot compatibility and isolated test-site setup helpers."""

import datetime as dt
import re
from random import Random

class SnapshotError(Exception):
	"""A refusal or failure with a message meant for the user."""


# ---------------------------------------------------------------- versions
def parse_version(text: str) -> tuple[int, int, int]:
	"""(major, minor, patch) from versions such as "16.54.0" or "1.0.0-beta.4"."""
	numbers = [int(n) for n in re.findall(r"\d+", text or "")[:3]]
	major, minor, patch = (numbers + [0, 0, 0])[:3]
	return major, minor, patch


def is_dev(version: str) -> bool:
	"""Whether a version is a development branch's, such as "17.0.0-dev" (develop).

	Such a version stays the same for weeks while the schema changes, so commits, not
	version numbers, tell those builds apart.
	"""
	return "dev" in (version or "")


def version_action(
	app: str,
	snapshot: str,
	bench: str,
	snapshot_commit: dict | None = None,
	bench_commit: dict | None = None,
) -> tuple[str, str]:
	"""What restoring needs for one app: ("same" | "migrate" | "refuse", reason).

	Same major and not newer than the bench: restore (and migrate when older).
	Newer at any level is a downgrade; a different major would not be the data
	this bench's generator makes. Either way, build a snapshot on this bench.

	Development versions (develop) compare commits instead, as {"commit", "date"}:
	the same commit is "same", an older or unknown one is migrated, a newer one refused.
	"""
	s, b = parse_version(snapshot), parse_version(bench)
	if s[0] == b[0] and (is_dev(snapshot) or is_dev(bench)):
		return dev_action(app, snapshot_commit or {}, bench_commit or {})
	if s == b:
		return "same", ""
	if s[0] != b[0]:
		return "refuse", f"{app} {snapshot} in the snapshot, {bench} on this bench: a different major version"
	if s > b:
		return "refuse", f"{app} {snapshot} in the snapshot is newer than {bench} on this bench"
	return "migrate", f"{app} {snapshot} -> {bench}"


def dev_action(app: str, snap: dict, ours: dict) -> tuple[str, str]:
	"""Version policy for development branches, by commit and commit date."""
	strip = lambda c: (c or "").removesuffix("-dirty")  # noqa: E731
	if strip(snap.get("commit")) and strip(snap.get("commit")) == strip(ours.get("commit")):
		return "same", ""
	snap_date, our_date = snap.get("date"), ours.get("date")
	if snap_date and our_date and snap_date > our_date:
		return "refuse", (
			f"{app} in the snapshot is from a newer development commit ({strip(snap.get('commit'))}, "
			f"{snap_date[:10]}) than this bench ({strip(ours.get('commit'))}, {our_date[:10]}); update the bench (bench update)"
		)
	return "migrate", f"{app} {strip(snap.get('commit')) or '?'} -> {strip(ours.get('commit')) or '?'} (development branch)"


def manifest_path(dump: str) -> str:
	return re.sub(r"\.sql\.gz$", "", dump) + ".json"


def company_identity(pack_id: str, seed: int) -> tuple[str, str]:
	"""The name and abbreviation a live install would generate for this seed."""
	from osduo_demo_gen import naming
	from osduo_demo_gen.locales import get_locale
	from osduo_demo_gen.packs import load_pack

	pack = load_pack(pack_id)
	name = get_locale(pack).company_name(Random(f"{seed}:company-name"), pack["company"]["industry_nouns"])
	return name, naming.abbreviation(name, set())


def fiscal_year(today: dt.date, locale=None) -> tuple[dt.date, dt.date]:
	"""The fiscal year containing today (the locale's; India: April to March)."""
	from osduo_demo_gen.locales import get_locale

	locale = locale or get_locale()
	start = locale.fiscal_year_starts(today, today)[0]
	return start, locale.fiscal_year_end(start)


def complete_setup(pack: str, seed: int = 1, company: str | None = None):
	"""Initialize an authorized disposable CI site."""
	from osduo_demo_gen.coordinator import mutation

	return mutation(_complete_setup)(pack, seed, company)


def _complete_setup(pack: str, seed: int, company: str | None):
	"""Run the setup wizard non-interactively, in the pack's country (India: INR).

	Creates the demo company, or the given company (CI: a neutral wizard company next to
	the demo's own).
	"""
	import frappe
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	from osduo_demo_gen.locales import get_locale
	from osduo_demo_gen.packs import load_pack

	locale = get_locale(load_pack(pack))

	if frappe.is_setup_complete():
		return
	if company:
		from osduo_demo_gen import naming

		name, abbr = company, naming.abbreviation(company, set())
	else:
		name, abbr = company_identity(pack, int(seed))
	start, end = fiscal_year(dt.date.today(), locale)
	result = setup_complete(
		{
			"language": "English",
			"country": locale.country,
			"timezone": locale.timezone,
			"currency": locale.currency,
			"company_name": name,
			"company_abbr": abbr,
			"chart_of_accounts": locale.wizard_chart,
			"fy_start_date": str(start),
			"fy_end_date": str(end),
		}
	)
	frappe.db.commit()
	if not frappe.is_setup_complete():
		raise SnapshotError(f"The setup wizard did not complete: {result}")
	print(f"Setup complete: {name} ({abbr})")
