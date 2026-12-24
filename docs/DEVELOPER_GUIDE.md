# Developer guide

Read [AGENTS.md](../AGENTS.md). The package version `16.1.0` is defined in `osduo_demo_gen/__init__.py`; Flit and the Desk API read the same version. The release tag is `v16.1.0`.

Keep developer mutation tests on the dedicated, egress-isolated test Bench. For authorization regression, omit the legacy isolation setting from site configuration; the test launcher can still enforce egress restrictions independently.

```sh
python3 -m unittest discover -s osduo_demo_gen/tests
ruff check osduo_demo_gen
node --check osduo_demo_gen/osduo_demo_data/page/demo_gen/demo_gen.js
uv build
```

Pure tests need Python 3.14 and PyYAML. Runtime-only tests skip if their modules are absent; invoke runtime tests with Bench on a dedicated test site to include Frappe and MariaDB assertions.

Add an industry as a declarative profile in `packs/industries.yml`, or as a validated YAML pack when more inheritance control is needed. Reuse scenario builders. Use per-concern RNG streams, stable plan keys and references through `ref()`. Set posting dates in the timeline and register generated records or explicit reuse; keep ERPNext insert/submit paths and report unsupported fields. Do not update golden fixtures to hide a change to the legacy packs.
