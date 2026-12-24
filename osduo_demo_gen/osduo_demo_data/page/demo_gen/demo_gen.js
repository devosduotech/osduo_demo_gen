// OSDuo DemoGen Desk page: plan, generate, verify and remove,
// progress of the background job, history and help. Server side: osduo_demo_gen.api.

const DG_API = "osduo_demo_gen.api.";
const DG_README = "https://github.com/devosduotech/osduo_demo_gen#readme";
const DG_POLL_MS = 4000; // while a job is queued or running (in case realtime is not connected)
const DG_WAIT_HINT_S = 10; // a queued job that has not started by then: no worker?

frappe.pages["demo-gen"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("OSDuo DemoGen"),
		single_column: true,
	});
	wrapper.demo_gen = new DemoGenPage(page);
};

frappe.pages["demo-gen"].on_page_show = function (wrapper) {
	if (wrapper.demo_gen) wrapper.demo_gen.refresh();
};

// A service message as dialog HTML. The service wraps its text at about 80 columns for the
// terminal; shown as-is in a narrow dialog, those line ends break lines a second time. So
// lines of one paragraph are joined and left to the dialog to wrap, and indented lines
// (the list of companies and their document counts) become a list.
function dg_message_html(text) {
	const esc = frappe.utils.escape_html;
	const out = [];
	let para = [];
	let items = [];
	const flush = () => {
		if (para.length) out.push(`<p>${esc(para.join(" "))}</p>`);
		if (items.length) out.push(`<ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`);
		para = [];
		items = [];
	};
	for (const line of String(text || "").split("\n")) {
		if (!line.trim()) flush();
		else if (/^\s/.test(line)) {
			if (para.length) out.push(`<p>${esc(para.join(" "))}</p>`), (para = []);
			items.push(line.trim());
		} else {
			if (items.length) flush();
			para.push(line.trim());
		}
	}
	flush();
	return out.join("");
}

class DemoGenPage {
	constructor(page) {
		this.page = page;
		this.verify_results = {};
		this.page.set_secondary_action(__("Refresh"), () => this.refresh(), "refresh");
		this.page.add_menu_item(__("Demo Data Runs"), () => frappe.set_route("List", "Demo Data Run"));
		this.page.add_menu_item(__("README"), () => window.open(DG_README, "_blank"));
		this.$body = $(`<div class="demo-gen">
			<style>
				.demo-gen { padding: var(--padding-md) var(--padding-lg); }
				.demo-gen .dg-card { padding: var(--padding-lg); margin-bottom: var(--margin-lg); }
				.demo-gen .dg-card h4 { margin: 0 0 var(--margin-md); font-size: var(--text-lg); }
				.demo-gen .dg-facts { display: grid; grid-template-columns: max-content 1fr; gap: 4px 16px; margin-bottom: var(--margin-md); }
				.demo-gen .dg-facts dt { color: var(--text-muted); font-weight: normal; }
				.demo-gen .dg-facts dd { margin: 0; }
				.demo-gen .dg-actions .btn { margin: 0 8px 8px 0; }
				.demo-gen .dg-log { max-height: 220px; overflow: auto; font-size: var(--text-sm); background: var(--subtle-fg); padding: 8px; border-radius: var(--border-radius); white-space: pre-wrap; }
				.demo-gen .dg-muted { color: var(--text-muted); }
				.demo-gen .dg-check { padding: 2px 0; }
				.demo-gen .dg-check .dg-ok { color: var(--green-600); }
				.demo-gen .dg-check .dg-fail { color: var(--red-600); }
				.demo-gen .dg-note { background: var(--subtle-accent); padding: 10px 12px; border-radius: var(--border-radius); margin: var(--margin-md) 0; }
				.demo-gen .dg-help code { white-space: pre-wrap; }
				.demo-gen .progress { height: 8px; margin: 8px 0; }
			</style>
			<div class="dg-version dg-muted"></div>
			<div class="dg-intro dg-muted" style="margin-bottom: var(--margin-lg)"></div>
			<div class="dg-safety dg-note"></div>
			<div class="dg-integration dg-muted"></div>
			<div class="dg-job"></div>
			<div class="dg-status"></div>
			<div class="dg-install"></div>
			<div class="dg-history"></div>
			<div class="dg-help"></div>
		</div>`).appendTo(this.page.main);
		this.$body
			.find(".dg-intro")
			.html(
				__(
					"{0} creates fictional ERPNext business transactions in a separate company and makes it the default while installed. Removal backs up the database, deletes registered demo documents and retains the company shell.",
					[
						'<a href="https://github.com/devosduotech/osduo_demo_gen" target="_blank" rel="noopener">OSDuo DemoGen</a>',
					]
				)
			);
		frappe.realtime.on("demo_gen_progress", (live) => this.on_live(live));
		this.render_help();
		// the first refresh comes from on_page_show, which follows on_page_load
	}

	// ------------------------------------------------------------ state
	async refresh() {
		clearTimeout(this.poll);
		let state;
		try {
			state = await frappe.xcall(DG_API + "get_state");
		} catch (e) {
			return; // frappe shows the error
		}
		const was_active = this.state && this.state.job.active;
		const safety_changed = this.state && (this.state.authorized !== state.authorized ||
			this.state.integration_error !== state.integration_error);
		this.state = state;
		this.$body.find(".dg-version").text(
			state.version ? __("Realistic Business Data. Ready for Demonstration. · OSDuo Tech LLP · v{0}", [state.version]) : ""
		);
		this.$body.find(".dg-safety").text(state.authorized
			? __("This site is authorized for demo operations. Use a demonstration or test site; fictional records affect accounting and stock and should not be generated in a live production database.")
			: __("Demo operations are disabled. The site operator must authorize demo data generation for this site."));
		this.$body.find(".dg-integration").text(state.integration_error || (state.authorized && !state.job.active
			? __("Integration safety checks passed. DemoGen checks again before execution; third-party integrations may still require review.")
			: __("DemoGen checks integration settings before modifying data.")));
		this.render_job();
		this.render_status();
		this.render_history();
		if (!state.job.active) {
			if (was_active || safety_changed || !this.form) this.render_install();
		} else {
			this.$body.find(".dg-install").empty();
			this.form = null;
		}
		if (frappe.get_route()[0] === "demo-gen") {
			this.poll = setTimeout(() => this.refresh(), state.job.active ? DG_POLL_MS : 15000);
		}
	}

	on_live(live) {
		if (!this.state) return;
		const before = this.state.job.status;
		Object.assign(this.state.job, live);
		this.render_job();
		if (["done", "failed"].includes(live.status) && before !== live.status) this.refresh();
	}

	// ------------------------------------------------------------ job progress
	render_job() {
		const $job = this.$body.find(".dg-job").empty();
		const job = this.state.job;
		if (!job.action || !job.status) return;
		const action = { uninstall: __("Removal"), install: __("Generation"), site: __("Site operation") }[job.action];
		const $card = $(`<div class="frappe-card dg-card"><h4></h4><div class="dg-body"></div></div>`).appendTo($job);
		const $b = $card.find(".dg-body");
		const title = {
			queued: __("{0}: queued", [action]),
			running: __("{0}: running", [action]),
			done: __("{0}: finished", [action]),
			failed: __("{0}: failed", [action]),
			stopped: __("{0}: stopped", [action]),
		}[job.status] || action;
		$card.find("h4").text(title);

		if (job.status === "queued") {
			// measured in the browser: server and browser clocks or time zones may differ
			if (this.queued_since?.key !== job.queued_at) this.queued_since = { key: job.queued_at, at: Date.now() };
			const seconds = (Date.now() - this.queued_since.at) / 1000;
			if (seconds <= DG_WAIT_HINT_S) setTimeout(() => this.render_job(), (DG_WAIT_HINT_S + 1) * 1000);
			$b.append(`<p>${__("Waiting for a background worker to pick up the job...")}</p>`);
			if (!this.state.workers || seconds > DG_WAIT_HINT_S) {
				$b.append(
					`<div class="dg-note">${__(
						"Waiting for a background worker (is bench start running?). The job runs on the long queue; {0} worker(s) listen to it now.",
						[this.state.workers]
					)}</div>`
				);
			}
		}
		if (job.status === "running" && job.total) {
			const pct = Math.floor((100 * (job.done || 0)) / job.total);
			const left = job.left != null ? __(", about {0} left", [this.duration(job.left)]) : "";
			$b.append(`<div class="progress"><div class="progress-bar" style="width:${pct}%"></div></div>`);
			$b.append(
				$("<p>").text(__("{0} of {1} {2}{3}", [job.done || 0, job.total, job.verb || "", left]))
			);
		} else if (job.status === "running" && job.message) {
			$b.append($("<p>").text(job.message));
		}
		if (job.status === "failed" && job.error) {
			$b.append($(`<pre class="dg-log" style="color: var(--red-600)"></pre>`).text(job.error));
		}
		if (job.status === "stopped") {
			$b.append(
				`<p>${__(
					"The job is no longer running (a worker restart or timeout). The run can be resumed: what was written is kept."
				)}</p>`
			);
		}
		if (job.status === "done") {
			$b.append($("<p>").text(job.message || __("Done.")));
		}
		if (job.lines && job.lines.length && job.status !== "queued") {
			const $details = $(`<details><summary class="dg-muted">${__("Log")}</summary><pre class="dg-log"></pre></details>`);
			$details.find("pre").text(job.lines.join("\n"));
			if (job.status !== "done") $details.attr("open", true);
			$b.append($details);
			const pre = $details.find("pre")[0];
			pre.scrollTop = pre.scrollHeight;
		}
	}

	// ------------------------------------------------------------ installed runs
	render_status() {
		const $s = this.$body.find(".dg-status").empty();
		const runs = this.state.runs;
		if (!runs.length) return;
		for (const run of runs) {
			const $card = $(`<div class="frappe-card dg-card">
				<h4></h4><dl class="dg-facts"></dl><div class="dg-notes"></div>
				<div class="dg-actions"></div><div class="dg-verify"></div></div>`).appendTo($s);
			$card.find("h4").append(
				$("<span>").text(run.company || __("Demo company")),
				" ",
				$(`<span class="indicator-pill ${this.color(run)}"></span>`).text(this.status_label(run))
			);
			const facts = [
				[__("Run"), run.name],
				[__("Country"), run.country_name || run.country],
				[__("Pack"), run.pack_label],
				[__("Size"), `${run.size}${run.months ? " (" + __("{0} months", [run.months]) + ")" : ""}`],
				[__("Seed"), run.seed],
				[__("Data up to"), run.end_date ? frappe.datetime.str_to_user(run.end_date) : ""],
				[__("Home state"), run.home_state],
				[
					__("Documents"),
					format_number(run.documents, null, 0) + (run.failed ? " " + __("({0} failed or skipped)", [run.failed]) : ""),
				],
				[__("Installed"), run.finished_at && run.status === "Completed" ? frappe.datetime.str_to_user(run.finished_at) : ""],
			];
			facts.splice(
				3,
				0,
				[
					__("Tax registration"),
					run.registration === "unregistered"
						? __("not registered (no {0})", [run.tax_id_name])
						: run.tax_id
						? __("registered, {0} {1} (imaginary)", [run.tax_id_name, run.tax_id])
						: __("registered"),
				]
			);
			const $dl = $card.find(".dg-facts");
			for (const [k, v] of facts) {
				if (v === undefined || v === null || v === "") continue;
				$dl.append($("<dt>").text(k), $("<dd>").text(v));
			}
			if (run.wizard) {
				$card.find(".dg-notes").append(
					`<div class="dg-note">${__(
						"Installed into your own company (CLI --use-wizard-company). Uninstall removes only the demo's documents, one by one, after a backup."
					)}</div>`
				);
			}
			const $a = $card.find(".dg-actions");
			const busy = this.state.job.active;
			const button = (label, cls, fn) =>
				$(`<button class="btn btn-sm ${cls}"></button>`).text(label).prop("disabled", busy).on("click", fn).appendTo($a);
			if (run.status === "Completed") button(__("Verify"), "btn-default", () => this.verify(run, $card));
			if (this.state.authorized) {
				if (["Failed", "Partial", "Interrupted", "Planned"].includes(run.status) || (run.stopped && run.status === "Running")) {
					button(__("Resume generation"), "btn-primary", () => this.resume(run));
				}
				button(["Uninstalling", "Removal Failed"].includes(run.status) ? __("Retry removal") : __("Preview removal"), "btn-danger", () => this.uninstall(run));
			}
			if (run.company_exists) {
				button(__("Open company"), "btn-default", () => frappe.set_route("Form", "Company", run.company));
			}
			if (run.company_exists && run.company !== this.state.default_company && !run.wizard) {
				$card.find(".dg-notes").append(
					`<div class="dg-muted">${__("The default company is now {0}; change it in Global Defaults.", [
						frappe.utils.escape_html(this.state.default_company || ""),
					])}</div>`
				);
			}
			if (this.verify_results[run.name]) this.show_checks($card.find(".dg-verify"), this.verify_results[run.name]);
		}
	}

	status_label(run) {
		if (run.stopped) return __("{0} (stopped)", [__(run.status)]);
		return __(run.status);
	}

	color(run) {
		if (run.stopped || ["Failed", "Partial", "Interrupted", "Removal Failed"].includes(run.status)) return "red";
		return { Completed: "green", Running: "orange", Planned: "orange", Uninstalling: "orange" }[run.status] || "gray";
	}

	async verify(run, $card) {
		const $v = $card.find(".dg-verify").html(`<p class="dg-muted">${__("Checking...")}</p>`);
		try {
			const r = await frappe.xcall(DG_API + "verify", { run: run.name });
			this.verify_results[run.name] = r.checks;
			this.show_checks($v, r.checks);
		} catch (e) {
			$v.empty();
		}
	}

	show_checks($v, checks) {
		const failed = checks.filter((c) => !c.ok).length;
		$v.empty().append(
			$("<p>").append(
				$("<strong>").text(
					failed ? __("{0} of {1} checks failed", [failed, checks.length]) : __("All {0} checks passed", [checks.length])
				)
			)
		);
		for (const c of checks) {
			const $row = $(`<div class="dg-check"><span></span> <span class="dg-name"></span> <span class="dg-muted"></span></div>`);
			$row.find("span").eq(0).addClass(c.ok ? "dg-ok" : "dg-fail").text(c.ok ? "✓" : "✗");
			$row.find(".dg-name").text(c.name);
			$row.find(".dg-muted").text(c.detail ? "· " + c.detail : "");
			$v.append($row);
		}
	}

	async uninstall(run) {
		const target = run.company || run.name;
		const summary = await frappe.xcall(DG_API + "preview_uninstall", { run: run.name });
		const count = (docs) => Object.values(docs).reduce((total, value) => total + value, 0);
		const preview = [
			__("Registered for removal: {0}. Reused records retained: {1}.", [count(summary.owned), count(summary.reused)]),
			__("A database backup is required."),
		];
		if (summary.company_shell_retained) preview.push(__("The demo company shell and implicit setup will be retained."));
		if (summary.conflicts.length) {
			frappe.msgprint(dg_message_html([__("Removal is blocked by references:"), ...summary.conflicts.slice(0, 20)].join("\n")));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Uninstall {0}", [run.name]),
			fields: [
				{
					fieldtype: "HTML",
					options: preview.map((line) => `<p>${frappe.utils.escape_html(line)}</p>`).join(""),
				},
				{ fieldname: "confirm_company", fieldtype: "Data", label: __("Type {0} to confirm", [target]), reqd: 1 },
			],
			primary_action_label: __("Uninstall"),
			primary_action: async (values) => {
				try {
					await frappe.xcall(DG_API + "start_uninstall", { run: run.name, confirm_company: values.confirm_company });
				} catch (e) {
					return; // frappe has shown the reason; the dialog stays open
				}
				d.hide();
				this.refresh();
			},
		});
		d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
		d.show();
	}

	async resume(run) {
		try {
			await frappe.xcall(DG_API + "resume_install", { run: run.name });
		} catch (e) {
			return;
		}
		this.refresh();
	}

	// ------------------------------------------------------------ install form
	async render_install() {
		const token = (this.install_token = (this.install_token || 0) + 1);
		const $i = this.$body.find(".dg-install").empty();
		this.form = null;
		if (this.state.runs.length) {
			$i.append(
				`<p class="dg-muted">${__("Remove the active run before starting another.")}</p>`
			);
			return;
		}
		if (!this.options) this.options = await frappe.xcall(DG_API + "get_install_options");
		if (token !== this.install_token) return; // a newer render started while this one waited
		$i.empty();
		const countries = this.options.countries;
		const $card = $(`<div class="frappe-card dg-card"><h4>${__("Install demo data")}</h4>
			<div class="dg-form"></div><div class="dg-size dg-muted"></div><div class="dg-warning"></div>
			<div class="dg-note"></div><div class="dg-actions"></div><div class="dg-preview"></div></div>`).appendTo($i);
		$card.find(".dg-note").html(
			__(
				"While the demo is installed you can switch the default company back at any time (Global Defaults). Installing into your own company is not offered here (CLI only)."
			)
		);
		const usable = (c) => !c.missing_apps.length && !c.site_problem;
		const first = countries.find((c) => c.is_site_country && usable(c)) || countries.find(usable) || countries[0];
		const form = new frappe.ui.FieldGroup({
			parent: $card.find(".dg-form"),
			fields: [
				{
					fieldname: "country",
					fieldtype: "Select",
					label: __("Country"),
					options: countries.map((c) => ({
						value: c.code,
						label: `${c.name} (${c.currency})${usable(c) ? "" : " - " + __("not on this site")}`,
					})),
					default: first.code,
					reqd: 1,
					change: () => this.on_country(),
				},
				{ fieldname: "industry", fieldtype: "Select", label: __("Industry"), reqd: 1, change: () => this.on_industry() },
				{ fieldname: "pack", fieldtype: "Select", label: __("Industry pack"), reqd: 1, change: () => this.on_pack() },
				{ fieldname: "size", fieldtype: "Select", label: __("Size"), reqd: 1, change: () => this.on_size() },
				{ fieldname: "registered", fieldtype: "Check", label: __("Registered for tax"), default: 1 },
				{ fieldtype: "Column Break" },
				{ fieldname: "home_state", fieldtype: "Select", label: __("Home state") },
				{
					fieldname: "company_name",
					fieldtype: "Data",
					label: __("Company name"),
					description: __("Leave empty for a generated name"),
				},
				{ fieldname: "reuse_company", fieldtype: "Check", label: __("Reuse a verified retained demo company") },
				{ fieldtype: "Column Break" },
				{ fieldname: "seed", fieldtype: "Int", label: __("Seed"), default: 1, description: __("Same seed, same data") },
				{
					fieldname: "end_date",
					fieldtype: "Date",
					label: __("Data up to"),
					default: frappe.datetime.get_today(),
				},
				{ fieldtype: "Section Break", label: __("Custom volumes") },
				...Object.entries(this.options.limits).map(([fieldname, [low, high]]) => ({
					fieldname, fieldtype: "Int", label: __(fieldname.replaceAll("_", " ")), hidden: 1,
					description: __("{0}–{1}. Leave blank for the pack default.", [low, high]),
				})),
				{ fieldtype: "Section Break", label: __("Optional modules and scenarios") },
				{ fieldname: "selection", fieldtype: "HTML" },
			],
		});
		form.make();
		this.form = form;
		this.$install_card = $card;
		$(`<button class="btn btn-default btn-sm dg-preview-button"></button>`)
			.text(__("Preview generation"))
			.on("click", () => this.preview())
			.appendTo($card.find(".dg-actions"));
		$(`<button class="btn btn-primary btn-sm"></button>`)
			.addClass("dg-install-button")
			.text(__("Generate"))
			.on("click", () => this.install())
			.appendTo($card.find(".dg-actions"));
		this.on_country();
	}

	country() {
		return this.options.countries.find((c) => c.code === this.form.get_value("country"));
	}

	pack() {
		const c = this.country();
		return c && c.packs.find((p) => p.name === this.form.get_value("pack"));
	}

	on_country() {
		const c = this.country();
		if (!c) return;
		const industry = this.form.get_field("industry");
		industry.df.options = [...new Set(c.packs.map((pack) => pack.industry))].sort();
		industry.refresh();
		this.form.set_value("industry", (c.packs.find((p) => p.name === c.default_pack) || c.packs[0]).industry);
		const home = this.form.get_field("home_state");
		home.df.options = c.home_states;
		home.refresh();
		const reg = this.form.get_field("registered");
		reg.df.label = c.registration_label; // translated on the server
		reg.df.read_only = c.unregistered.offered ? 0 : 1;
		reg.df.description = c.unregistered.offered
			? __("Untick for a business not registered for {0}: no {0} on sales, and the {0} paid on purchases becomes part of the cost.", [c.tax])
			: c.unregistered.reason;
		reg.refresh();
		this.form.set_value("registered", 1);
		const $w = this.$install_card.find(".dg-warning").empty();
		if (c.missing_apps.length) {
			$w.append(
				`<div class="dg-note" style="color: var(--red-600)">${__("{0} needs these apps installed on the site first: {1}", [
					c.name,
					c.missing_apps.join(", "),
				])}</div>`
			);
		}
		if (c.site_problem) {
			$w.append($(`<div class="dg-note" style="color: var(--red-600)"></div>`).text(c.site_problem));
		}
		this.$install_card.find(".dg-install-button").prop("disabled", !!(c.missing_apps.length ||
			c.site_problem || !this.state.authorized || this.state.integration_error));
		this.on_industry();
	}

	on_industry() {
		const c = this.country();
		const choices = c.packs.filter((p) => p.industry === this.form.get_value("industry"));
		if (!choices.length) return;
		const pack = this.form.get_field("pack");
		pack.df.options = choices.map((p) => ({ value: p.name, label: p.title }));
		pack.refresh();
		this.form.set_value("pack", (choices.find((p) => p.name === c.default_pack) || choices[0]).name);
		this.on_pack();
	}

	on_pack() {
		const p = this.pack();
		if (!p) return;
		const size = this.form.get_field("size");
		size.df.options = p.sizes.map((s) => ({ value: s.size, label: s.size }));
		size.refresh();
		if (!p.sizes.find((s) => s.size === this.form.get_value("size"))) this.form.set_value("size", p.sizes[0].size);
		this.form.set_value("home_state", p.home_state);
		const $selection = this.form.get_field("selection").$wrapper.empty();
		$selection.append($("<p>").text(__("Required modules: {0}", [p.core_modules.join(", ")])));
		for (const [kind, list] of [
			["modules", p.available_modules.filter((module) => !p.core_modules.includes(module))],
			["scenarios", p.scenarios],
		]) {
			const $section = $("<div>").appendTo($selection);
			$section.append($("<strong>").text(__(kind) + ": "));
			if (!list.length) $section.append($("<span>").text(__("None offered for this pack")));
			for (const key of list) {
				$("<label class='checkbox-inline'>")
					.append($("<input type='checkbox' checked>").attr({ "data-kind": kind, value: key }))
					.append(document.createTextNode(" " + __(key)))
					.appendTo($section);
			}
		}
		$selection.off(".dgSelection").on("change.dgSelection", "input", () => {
			const enabled = new Set(p.core_modules);
			$selection.find('input[data-kind="modules"]:checked').each((_, row) => enabled.add(row.value));
			$selection.find('input[data-kind="scenarios"]').each((_, row) => {
				row.disabled = !enabled.has(this.options.scenario_modules[row.value]);
			});
			this.on_size();
		});
		this.on_size();
	}

	on_size() {
		const p = this.pack();
		const s = p && p.sizes.find((x) => x.size === this.form.get_value("size"));
		const projects = this.form.get_field("selection").$wrapper
			.find('input[data-kind="scenarios"][value="projects"]:checked:not(:disabled)').length > 0;
		for (const key of Object.keys(this.options.limits)) {
			this.form.set_df_property(key, "hidden", s?.size !== "custom" || (key === "projects" && !projects));
		}
		this.$install_card.find(".dg-size").text(s ? __("{0}: {1} months by default. Preview to count planned documents.", [s.size, s.months]) : "");
		this.$install_card.find(".dg-preview").empty();
	}

	request_values() {
		const values = this.form.get_values();
		if (!values) return;
		values.unregistered = values.registered ? 0 : 1;
		delete values.registered;
		delete values.industry;
		const pack = this.pack();
		const dataset = {};
		if (values.reuse_company) dataset.reuse_company = true;
		delete values.reuse_company;
		if (pack.scenarios.length) {
			const $choices = this.form.get_field("selection").$wrapper;
			for (const key of ["modules", "scenarios"]) {
				dataset[key] = $choices.find(`input[data-kind="${key}"]:checked:not(:disabled)`).map((_, row) => row.value).get();
			}
		}
		for (const key of Object.keys(this.options.limits)) {
			if (values.size === "custom" && values[key] && (key !== "projects" || dataset.scenarios?.includes("projects"))) {
				dataset[key] = Number(values[key]);
			}
			delete values[key];
		}
		if (Object.keys(dataset).length) values.dataset = JSON.stringify(dataset);
		return values;
	}

	async preview() {
		const values = this.request_values();
		if (!values) return;
		const result = await frappe.xcall(DG_API + "preview_install", values);
		const $summary = this.$install_card.find(".dg-preview").empty();
		$summary.append($("<p>").text(__("{0} planned documents over {1} months. Company setup documents may add to this count.", [result.planned, result.months])));
		$summary.append($("<p>").text(__("Resolved modules: {0}. Scenarios: {1}.", [result.modules.join(", "), result.scenarios.join(", ") || __("Core only")])));
		$summary.append($("<p>").text(__("Operational warehouses: {0}", [result.warehouses.join(", ")])));
		for (const problem of result.missing_capabilities) $summary.append($("<p class='text-danger'>").text(problem));
		const $counts = $("<ul>").appendTo($summary);
		for (const [doctype, count] of Object.entries(result.by_doctype)) $counts.append($("<li>").text(`${doctype}: ${count}`));
	}

	async install(force = 0) {
		const values = this.request_values();
		if (!values) return;
		let r;
		try {
			r = await frappe.xcall(DG_API + "start_install", { ...values, force });
		} catch (e) {
			return; // frappe has shown the refusal
		}
		if (r.confirm) {
			frappe.confirm(
				`${dg_message_html(r.confirm)}<p><b>${frappe.utils.escape_html(
					r.question || __("Install anyway?")
				)}</b></p>`,
				() => this.install(1)
			);
			return;
		}
		frappe.show_alert({ message: __("Install queued"), indicator: "blue" });
		this.refresh();
	}

	// ------------------------------------------------------------ history and help
	render_history() {
		const $h = this.$body.find(".dg-history").empty();
		const rows = this.state.history;
		if (!rows.length) return;
		const $card = $(`<div class="frappe-card dg-card"><h4>${__("Recent runs")}</h4>
			<div class="table-responsive"><table class="table table-sm"><thead><tr></tr></thead><tbody></tbody></table></div>
			<a class="dg-all"></a></div>`).appendTo($h);
		for (const k of [__("Run"), __("Status"), __("Pack"), __("Size"), __("Company"), __("Started"), __("Finished")]) {
			$card.find("thead tr").append($("<th>").text(k));
		}
		for (const r of rows) {
			const $tr = $("<tr>").appendTo($card.find("tbody"));
			$tr.append(
				$("<td>").append($("<a>").text(r.name).attr("href", `/desk/demo-data-run/${encodeURIComponent(r.name)}`)),
				$("<td>").text(__(r.status)),
				$("<td>").text(r.pack_label),
				$("<td>").text(r.size),
				$("<td>").text(r.company || ""),
				$("<td>").text(r.started_at ? frappe.datetime.str_to_user(r.started_at) : ""),
				$("<td>").text(r.finished_at ? frappe.datetime.str_to_user(r.finished_at) : "")
			);
		}
		$card
			.find(".dg-all")
			.text(__("All runs and their events"))
			.attr("href", "#")
			.on("click", (e) => {
				e.preventDefault();
				frappe.set_route("List", "Demo Data Run");
			});
	}

	render_help() {
		const code = (s) => `<code>${frappe.utils.escape_html(s)}</code>`;
		const $help = $(`<div class="frappe-card dg-card dg-help"><details><summary><h4 style="display:inline">${__(
			"Help and command line"
		)}</h4></summary><div class="dg-help-body" style="margin-top: var(--margin-md)"></div></details></div>`);
		$help.find(".dg-help-body").html(`
			<p>${__(
				"DemoGen is separate from ERPNext's built-in demo data: it never uses ERPNext's 'Delete Demo Data' item. Remove DemoGen data here or with the command line."
			)}</p>
			<p><strong>${__("Sizes")}</strong>: ${__(
				"Small: 3 months; medium: 12 months; large: 24 months. Custom volumes can be previewed before generation."
			)}</p>
			<p><strong>${__("The same from the command line")}</strong></p>
			<p>${code("bench --site SITE demo-gen install --country IN --size medium")}<br>
			${code("bench --site SITE demo-gen status")}<br>
			${code("bench --site SITE demo-gen verify")}<br>
			${code("bench --site SITE demo-gen uninstall")}<br>
			${code("bench --site SITE demo-gen history")}</p>
			<p>${code("bench --site SITE demo-gen uninstall --preview")}</p>
			<p><strong>${__("Snapshots")}</strong>: ${__(
				"Snapshot building and restoration are disabled in this release candidate."
			)}</p>
			<p><a href="${DG_README}" target="_blank" rel="noopener">${__("README: the full guide")}</a></p>
		`);
		this.$body.find(".dg-help").replaceWith($help);
	}

	duration(seconds) {
		seconds = Math.max(0, Math.round(seconds));
		if (seconds < 90) return __("{0} s", [seconds]);
		return __("{0} min", [Math.round(seconds / 60)]);
	}
}
