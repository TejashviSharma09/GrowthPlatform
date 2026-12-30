# Risk and assumption register

All entries are open until verified. Review at each phase exit, record evidence
reference, owner and outcome. H/M/L are qualitative estimates, not measured probabilities.

| ID | Risk or assumption | Impact | Owner | Mitigation / verification |
|---|---|---|---|---|
| R01 | Owners lack a repeated, costly pain | H | Founder | 20 interviews; three owners with matching evidence |
| R02 | Existing tools already solve it cheaply | H | Founder | Inspect current tools; offer setup only or decline |
| R03 | Owners praise demo but will not pay | H | Founder | Test scoped paid offer; change offer after 50 qualified conversations without willingness |
| R04 | Staff cannot track outcomes or have no capacity | H | Founder | Identify accountable operator and baseline; block live automation without ownership |
| R05 | Missing permission or sensitive data exposure | H | Founder | Synthetic demo only; delegated access, explicit allowed purpose and offboarding before live |
| R06 | Overbuilding six verticals and 130 features | H | Founder | One workflow and pilot; phase gates; configuration over forks |
| R07 | Integration/vendor pricing or access unverified | M | Founder | Fake adapters; verify actual terms and costs before sale |
| R08 | Solo founder time and support costs underestimated | H | Founder | Track hours, cap concurrent pilots at two, set support limits |
| R09 | Cross-tenant disclosure or duplicated mutations | H | Engineering | Tenant-scoped authorization, DB invariants and regression tests before live |
| R10 | Pilot outcome cannot be attributed to workflow | M | Founder | Comparable baseline and cohort, verified results, disclose uncertainty |
| R11 | Main branch lacks protection | M | Founder | Configure appropriate rules after CI is established; review every patch |
| R12 | Roadmap detail mistaken for completed work | M | Founder | Evidence-based tracker and separate technical/commercial release gates |
| R13 | Local bootstrap database identity incorrectly reused for live data | H | Engineering | Replace with separate restricted runtime and migration identities in Phase 2; do not expose this DB |
| R14 | ESLint 9 plugin compatibility and deprecation | M | Engineering | Review peer compatibility and upgrade to a maintained major before live release; no forced peer resolution |
