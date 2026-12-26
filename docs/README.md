# docs

Documentation for this repo.

`ARCHITECTURE.md` and `IMPLEMENTATION_PROMPTS.md` are generated from the source by
`/reverse-engineer-repo`; run it again when they are stale. Each carries the commit it was generated from, and
`/squash-funday-to-evolution` refuses to squash when anything other than `docs/` and the project's version changed
after that commit. `GENERATIONAL_SOFTWARE_ENGINEERING.md` describes the branch and release model the skills follow.

[`REQUIREMENTS.md`](REQUIREMENTS.md) (what this generation must do and how each step is accepted) and
[`DECISIONS.md`](DECISIONS.md) (decisions, reasons and dependency licences) are written by hand.
[`EVALUATION.md`](EVALUATION.md) records how the generation measures up to the requirements, and
[`REPO_REVIEW.md`](REPO_REVIEW.md) holds the findings that `/review-repo` keeps current.
[`inherited/`](inherited/) holds frozen copies of the docs this generation started from.
