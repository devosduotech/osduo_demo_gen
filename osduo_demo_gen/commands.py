"""The `bench --site <site> demo-gen ...` commands.

    demo-gen list-packs
    demo-gen install --country IN|US|AE|DE [--pack furniture_store]
                     [--size small|medium|large] [--seed N] [--end-date YYYY-MM-DD]
                     [--home-state TN] [--demo-company-name NAME] [--use-wizard-company]
                     [--unregistered] [--force]
    demo-gen configure
    demo-gen status
    demo-gen history [--run DD-RUN-00001] [--limit 10]
    demo-gen verify [--run DD-RUN-00001]
    demo-gen uninstall [--run DD-RUN-00001] [--preview]

Thin wrappers over osduo_demo_gen.service, like the desk page (api.py).
"""

import json

import click
from frappe.commands import get_site, pass_context

from osduo_demo_gen.packs import SIZES

COUNTRY_HELP = 'Country of the demo (required): IN, US, AE or DE, or the name, e.g. India, "United States", UAE, Germany (case, spaces and hyphens ignored)'
PACK_HELP = "Pack name (see list-packs). Default: the country's default pack"


def _connect(context):
	import frappe

	site = get_site(context)
	frappe.init(site=site)
	frappe.connect()
	return site


def _no_page_job():
	"""The desk page runs install and uninstall as a background job; one at a time per site."""
	from osduo_demo_gen import jobs
	from osduo_demo_gen.service import DemoDataError

	if jobs.job_active():
		raise DemoDataError(
			f"A DemoGen job started from the desk page is {jobs.job_status()} on this site; "
			"wait for it to finish (see /desk/demo-gen)"
		)


def _run(context, fn):
	import frappe

	from osduo_demo_gen.packs import PackError
	from osduo_demo_gen.service import DemoDataError

	_connect(context)
	try:
		return fn()
	except (DemoDataError, PackError) as e:
		raise click.ClickException(str(e)) from e
	finally:
		frappe.destroy()


@click.group("demo-gen")
def demo_gen():
	"""Install, check and remove realistic demo data for ERPNext: India, the US (Texas), the UAE and Germany.

	install needs --country (IN, US, AE or DE; no default, so the country
	is always a deliberate choice); --pack is optional (the country's default pack).
	India: INR prices, customers and suppliers with GSTINs, GST through india_compliance
	(which must be installed); --unregistered --force for a business not registered for GST.
	US: a Texas business selling in Texas, USD, sales and use tax.
	AE: a VAT-registered Dubai business, AED, 5% VAT (ERPNext's UAE VAT 201 report).
	DE: a Munich GmbH, EUR, SKR04 chart, 19% / 7% VAT (ERPNext's German tax templates).
	--unregistered --force: no sales tax, purchase tax is a cost (IN; AE below the VAT
	threshold; DE Kleinunternehmer). Refused for the US.
	--use-wizard-company needs the default company in that country and currency.
	"""


@demo_gen.command("list-packs")
def list_packs():
	from osduo_demo_gen.locales import get_locale
	from osduo_demo_gen.packs import default_packs
	from osduo_demo_gen.packs import list_packs as _list

	by_name = {}
	for p in _list():
		by_name.setdefault(p["pack"], []).append(p)
	click.echo(f"{'Pack':<24} {'Countries':<10} {'Sizes':<22} Title")
	for name in sorted(by_name):
		versions = by_name[name]
		countries = ", ".join(sorted({v["country"] for v in versions}))
		sizes = ", ".join(s for s in SIZES if any(s in v["sizes"] for v in versions))
		titles = "; ".join(sorted({f"{v['title']}" for v in versions}))
		click.echo(f"{name:<24} {countries:<10} {sizes:<22} {titles}")
	defaults = default_packs()
	click.echo(
		"Default pack per country: "
		+ ", ".join(f"{code} ({get_locale(code).country}) {defaults[code]}" for code in sorted(defaults))
	)


@demo_gen.command("install")
@click.option("--country", required=True, help=COUNTRY_HELP)
@click.option("--pack", help=PACK_HELP)
@click.option(
	"--size",
	default="medium",
	show_default=True,
	type=click.Choice((*SIZES, "custom")),
	help="small: 3 months, about 300 documents, 1 min; medium: 12 months, about 1,200, 5 min; large: 24 months, about 19,000, 1-2 h",
)
@click.option("--seed", default=1, show_default=True, type=int, help="Same seed, same data")
@click.option("--end-date", help="Last day of generated data (default: today)")
@click.option("--home-state", help="State of the demo company: India: name, code (TN, KA) or GST state code (33); US: TX only; UAE: emirate (DU, AZ, SH...). Default: the pack's")
@click.option(
	"--demo-company-name", help="Name for the new demo company (default: generated from the seed)"
)
@click.option(
	"--use-wizard-company",
	is_flag=True,
	help="Generate into the existing default company instead of a new one. "
	"Needs --force only if that company already has transactions",
)
@click.option(
	"--unregistered",
	is_flag=True,
	help="A business not registered for sales tax: none on sales, tax paid on purchases is a cost. "
	"IN, AE and DE (Kleinunternehmer); not US. Needs --force (the demo's turnover is above the threshold)",
)
@click.option(
	"--force",
	is_flag=True,
	help="Confirm the existing-transaction or unregistered-tax warning",
)
@click.option("--verbose", is_flag=True, help="At the end, list what was created per doctype")
@click.option("--dataset", help="JSON configuration: custom volumes, module and scenario lists")
@pass_context
def install(
	context,
	country,
	pack,
	size,
	seed,
	end_date,
	home_state,
	demo_company_name,
	use_wizard_company,
	unregistered,
	force,
	verbose,
	dataset,
):
	"""Install demo data. Re-running the same command resumes an interrupted install."""
	from osduo_demo_gen import service

	def go():
		_no_page_job()
		run = service.install(
			pack,
			size,
			seed,
			end_date,
			home_state,
			demo_company_name,
			use_wizard_company,
			force,
			log=_log,
			unregistered=unregistered,
			country=country,
			dataset=dataset,
		)
		_log(f"{run.name} completed: {_documents(run.totals())} in {run.doc.company}{_took(run)}")
		if verbose:
			_counts_table(run.counts())
		click.echo("Check it with: demo-gen verify. Remove it with: demo-gen uninstall.")

	_run(context, go)


@demo_gen.command("configure")
@pass_context
def configure(context):
	"""Apply and re-check the demo-site defaults required for generation."""
	from osduo_demo_gen import install

	def go():
		changes = install.configure_demo_site()
		if changes:
			for line in changes:
				click.echo(line)
			click.echo("Restart Bench processes so site configuration takes effect in long-lived workers.")
		else:
			click.echo("Demo site is already configured for OSDuo DemoGen.")

	_run(context, go)


@demo_gen.command("preview")
@click.option("--country", required=True, help=COUNTRY_HELP)
@click.option("--pack", help=PACK_HELP)
@click.option("--size", default="small", type=click.Choice((*SIZES, "custom")))
@click.option("--seed", default=1, type=int)
@click.option("--end-date")
@click.option("--home-state")
@click.option("--demo-company-name", "company")
@click.option("--unregistered", is_flag=True)
@click.option("--dataset", help="JSON configuration: custom volumes, module and scenario lists")
@pass_context
def preview(context, **options):
	"""Resolve dependencies and print the document plan summary without writing."""
	import json

	from osduo_demo_gen import service

	_run(context, lambda: click.echo(json.dumps(service.preview(**options), indent=2)))


@demo_gen.command("status")
@pass_context
def status(context):
	"""What is installed now, in short. See history for past runs."""
	from osduo_demo_gen import service

	def go():
		s = service.status()
		if not s["runs"]:
			click.echo("No demo data runs on this site")
			return
		for r in s["active"]:
			click.echo(f"{r.name}  {r.status}: {_describe(r)}")
			click.echo(f"    {_documents(r['totals'])}; since {_when(r.finished_at or r.started_at)}")
		if not s["active"]:
			last = s["latest"]
			click.echo(f"No demo data installed (last run {last.name}, {last.status.lower()} {_when(last.finished_at)})")
		parts = ", ".join(f"{n} {st.lower()}" for st, n in sorted(s["by_status"].items()))
		click.echo(f"Runs on this site: {s['runs']} ({parts}). Details: demo-gen history")

	_run(context, go)


@demo_gen.command("history")
@click.option("--run", "run_name", help="Only this run, plus what it created per doctype")
@click.option("--limit", default=20, show_default=True, help="Number of events to show")
@pass_context
def history(context, run_name, limit):
	"""Install and uninstall events of all runs, newest first."""
	from osduo_demo_gen import service

	def go():
		runs = service.history(run_name)
		if not runs:
			click.echo("No demo data runs on this site")
			return
		timeline = []
		for r in runs:
			for i, (at, text, starts_install) in enumerate(_events(r["events"])):
				if starts_install:
					text += f": {_details(r)}"
				timeline.append((at, r.name, i, text))  # i orders events within the same second
		timeline.sort(key=lambda t: t[:3], reverse=True)
		for at, name, _, text in timeline[:limit]:
			click.echo(f"{_when(at)}  {name}  {text}")
		if len(timeline) > limit:
			click.echo(f"... {len(timeline) - limit} older events (--limit)")
		if run_name:
			r = runs[0]
			click.echo(f"\n{r.name} is {r.status.lower()} now.")
			_doctype_table(r["installed"], r["current"])

	_run(context, go)


def _details(r) -> str:
	"""What the run generates. The data period ends on end_date; it is not an event time."""
	months = f"{r.months} months of data" if r.get("months") else "data"
	return f"{_pack(r)}/{r.size} seed {r.seed}, {months} up to {r.end_date}, company {r.company or '-'}"


def _pack(r) -> str:
	"""The run's pack with its country, e.g. "furniture_store (US)"."""
	from osduo_demo_gen.packs import describe

	return describe(r.pack)


def _describe(r) -> str:
	return f"{_pack(r)}/{r.size} seed {r.seed}, data up to {r.end_date}, company {r.company or '-'}"


def _when(value) -> str:
	return str(value)[:16] if value else "-"


PRESENT = ("Created", "Submitted", "Reused")


def _documents(totals: dict) -> str:
	text = f"{sum(totals.get(s, 0) for s in PRESENT)} documents"
	problems = {s: totals[s] for s in ("Failed", "Skipped") if totals.get(s)}
	if problems:
		text += " (" + ", ".join(f"{n} {s.lower()}" for s, n in problems.items()) + ")"
	return text


def _events(events: list[dict]) -> list[tuple[str, str, bool]]:
	"""(time, text, starts an install) for each status change, labelled by what it means."""
	from osduo_demo_gen.dates import to_datetime

	out, phase, started = [], "install", None
	for e in events:
		st = e["status"]
		first = False
		if st == "Running":
			first = phase == "install" and started is None
			label = "install started" if first else "install resumed"
			phase, started = "install", e["at"]
		elif st == "Uninstalling":
			label, phase, started = "uninstall started", "uninstall", e["at"]
		elif st == "Completed":
			label = "installed"
		elif st == "Uninstalled":
			label = "uninstalled"
		else:
			label = f"{phase} failed"
		text = label
		if st in ("Completed", "Uninstalled", "Failed") and started:
			seconds = (to_datetime(e["at"]) - to_datetime(started)).total_seconds()
			text += f" after {_duration(seconds)}"
		if e.get("documents"):
			text += " (" + ", ".join(f"{s} {n}" for s, n in sorted(e["documents"].items())) + ")"
		if e.get("error"):
			text += f": {e['error']}"
		out.append((e["at"], text, first))
	return out


def _duration(seconds: float) -> str:
	from osduo_demo_gen.progress import duration

	return duration(seconds)


def _log(message: str):
	"""Echo with a timestamp, so each step shows when it happened."""
	import datetime

	import frappe
	from frappe.utils import now_datetime

	# the site's time zone when connected; snapshot commands run without a site
	when = now_datetime() if getattr(frappe.local, "conf", None) and frappe.db else datetime.datetime.now()
	click.echo(f"{when:%Y-%m-%d %H:%M:%S}  {message}")


def _took(run) -> str:
	"""Time since the latest start (install or uninstall), e.g. " after 4 min"."""
	from frappe.utils import now_datetime

	from osduo_demo_gen.dates import to_datetime

	starts = [e["at"] for e in run.events() if e["status"] in ("Running", "Uninstalling")]
	if not starts:
		return ""
	return f" after {_duration((now_datetime() - to_datetime(starts[-1])).total_seconds())}"


def _counts_table(counts: dict):
	click.echo(f"    {'Doctype':<28} Documents")
	for doctype, states in sorted(counts.items()):
		click.echo(f"    {doctype:<28} " + ", ".join(f"{s} {n}" for s, n in sorted(states.items())))


def _doctype_table(installed: dict, current: dict):
	click.echo(f"    {'Doctype':<28} {'Installed':<26} Now")
	for doctype in sorted(set(installed) | set(current)):
		fmt = lambda states: ", ".join(f"{s} {n}" for s, n in sorted((states or {}).items())) or "-"  # noqa: E731
		click.echo(f"    {doctype:<28} {fmt(installed.get(doctype)):<26} {fmt(current.get(doctype))}")


@demo_gen.command("verify")
@click.option("--run", "run_name", help="Run to check (default: the latest completed run)")
@pass_context
def verify(context, run_name):
	"""Check ledgers, aging, stock, registry and screen coverage. Exits 1 if any check fails."""
	from osduo_demo_gen import service

	def go():
		run, checks = service.verify(run_name)
		click.echo(f"{run.name} ({run.doc.company})")
		for c in checks:
			mark = click.style("ok  ", fg="green") if c.ok else click.style("FAIL", fg="red")
			click.echo(f"  {mark} {c.name}: {c.detail}")
		failed = [c for c in checks if not c.ok]
		click.echo(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
		return not failed

	if not _run(context, go):
		raise click.exceptions.Exit(1)


@demo_gen.command("uninstall")
@click.option("--run", "run_name", help="Run to remove (default: the only active run)")
@click.option("--yes", is_flag=True, help="Do not ask for confirmation")
@click.option("--preview", is_flag=True, help="Show registry ownership and transaction conflicts without removing data")
@pass_context
def uninstall(context, run_name, yes, preview):
	"""Back up and remove a run's registered demo documents."""
	import json

	from osduo_demo_gen import service
	from osduo_demo_gen.coordinator import require_idle
	from osduo_demo_gen.uninstall import preview as removal_preview

	def go():
		_no_page_job()
		require_idle()
		target = service.removal_run(run_name)
		click.echo(json.dumps(removal_preview(target), indent=2))
		if preview:
			return
		if not yes:
			click.confirm(f"Delete registered demo data of {target.name}?", abort=True)
		run = service.uninstall(target.name, log=_log, confirmed=True)
		_log(f"{run.name} uninstalled{_took(run)}")

	_run(context, go)


@demo_gen.command("dispose-site")
@click.option("--confirm-site", required=True, help="Repeat the exact site name to confirm disposal")
@click.option("--yes", is_flag=True, help="Confirm destruction of demo transactions on this dedicated test site")
@pass_context
def dispose_site(context, confirm_site, yes):
	"""Back up and remove all demo runs on a designated disposable test site."""
	from osduo_demo_gen.setup.disposal import dispose_site as _dispose

	if not yes:
		raise click.ClickException("Site disposal requires --yes and --confirm-site <exact site name>.")
	_run(context, lambda: click.echo(json.dumps(_dispose(confirm_site, log=_log), indent=2)))


@demo_gen.group("snapshot")
def snapshot():
	"""Snapshot operations (disabled pending restoration acceptance)."""


@snapshot.command("build")
def snapshot_build():
	raise click.ClickException("Snapshot building is disabled in this release candidate.")


@snapshot.command("new-site")
def snapshot_new_site():
	raise click.ClickException("Snapshot restoration is disabled in this release candidate.")


commands = [demo_gen]
