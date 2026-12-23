# Implementation and release sequence

1. Compare `01d5b4f` behavior and golden fixtures with the feature branch. Rebrand metadata and site ownership, retaining licence and notices.
2. Put execution safety and recovery ahead of new scenarios. Disable public snapshot machinery and unsafe removal. Exercise the lock using independent database connections and test backed-up removal with shared links.
3. Extend configuration and reuse the trading planner. Add shared industry workflows to the profile catalogue and expose the resolved plan through CLI and Desk.
4. Run standalone, schema, package and browser syntax checks, then integration on a dedicated v16/India Compliance site. Subsequent runtime acceptance must include the localization variants, every industry profile, external channel blocking and cleanup integrity.
5. Complete requirements left partial in the traceability matrix, exercise a real worker and browser sessions, and repeat the full acceptance suite before any customer rollout or release publishing.
