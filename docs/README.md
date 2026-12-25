# docs

Documentation for this repo.

`ARCHITECTURE.md` and `IMPLEMENTATION_PROMPTS.md` are generated from the source by
`/reverse-engineer-repo`; run it again when they are stale. Each carries the commit it was generated from, and
`/squash-funday-to-evolution` refuses to squash when anything other than `docs/` and the version files changed after
that commit. `GENERATIONAL_SOFTWARE_ENGINEERING.md` describes the branch and release model the skills follow.

[`REQUIREMENTS.md`](REQUIREMENTS.md) (what this generation must do and how each step is accepted) and
[`DECISIONS.md`](DECISIONS.md) (decisions, reasons and dependency licences) are written by hand.
[`inherited/`](inherited/) holds frozen copies of the docs this generation started from.
