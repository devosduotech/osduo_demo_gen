# Developer guide

Read [AGENTS.md](../AGENTS.md). Python package version `1.0.0rc1` is the PEP 440 representation of the proposed `v1.0.0-rc.1` release.

```sh
python3 -m unittest discover -s osduo_demo_gen/tests
ruff check osduo_demo_gen
node --check osduo_demo_gen/osduo_demo_data/page/demo_gen/demo_gen.js
uv build
```

Pure tests need Python 3.14 and PyYAML. Runtime-only tests skip if their modules are absent; invoke runtime tests with Bench on a dedicated test site to include Frappe and MariaDB assertions.

Add an industry as a declarative profile in `packs/industries.yml`, or as a validated YAML pack when more inheritance control is needed. Reuse scenario builders. Use per-concern RNG streams, stable plan keys and references through `ref()`. Set posting dates in the timeline and register generated records or explicit reuse; keep ERPNext insert/submit paths and report unsupported fields. Do not update golden fixtures to hide a change to the legacy packs.
