---
name: review-repo
description: Run a full-repo code quality, security, and architecture review, updating docs/REPO_REVIEW.md in place — re-verifying every previously open finding's current status before looking for new ones. Use when asked to "review the repo", "do a full repo review", "run the review skill", or to refresh docs/REPO_REVIEW.md.
---

# Full repo review

Produces and maintains `docs/REPO_REVIEW.md`, a living findings doc covering
code quality/correctness, security, and architecture/doc-consistency across
the whole repository. This skill's very first step is reading its own prior
output — tracking whether each finding got fixed is the entire point of a
review that repeats over time.

This process only reports. It never applies fixes and never commits — those
are separate, explicitly-requested follow-ups.

It is repo-agnostic: it works on a brand-new repo with no prior review, no
tests, and little or no source, as well as a mature one.

## Steps

1. **Read the current `docs/REPO_REVIEW.md`.** If it doesn't exist yet,
   this is the first run: create `docs/` if needed and start a skeleton
   file (title, a `## Review History` section, and a heading per severity
   category from step 5) so step 6 has a structure to update. There are no
   prior findings to re-verify; skip to step 2. Otherwise, extract every
   `[OPEN]` finding's file:line and claim.

2. **Baseline checks** (read-only, run first, sequentially). Detect the
   repo's own test, lint, format-check, and type-check/build commands from
   its manifests (`pyproject.toml`, `package.json`, `Cargo.toml`,
   `go.mod`, …), `Makefile`/task runner, CI config, and README. Run only
   read-only ones; don't install dependencies or modify files without
   asking. Record the results (pass counts, any known-vs-new failures) —
   this becomes the new Review History entry's baseline line. If no
   baseline tooling exists, record "no baseline tooling found" and list it
   as a Test Coverage Gap.

3. **Re-verify every existing `[OPEN]` finding against current source** —
   directly, not from memory of what "should" have been fixed by other
   work since the last review. For each:
   - Still present, unchanged → leave `[OPEN]`, update the file:line/
     scenario if the surrounding code moved.
   - No longer present → change the tag to `[FIXED <date>]` and add one
     sentence on what changed (a commit hash if handy, otherwise a brief
     description). Do not delete the entry — the doc's value is the
     resolution history.
   - Still present but the scenario needs updating (e.g. a refactor
     changed the exact repro) → keep `[OPEN]`, rewrite the scenario.

4. **Fresh sweep, scaled to what exists.** Re-derive the scope from the
   tree every run; never assume it matches the last run.
   - **No source yet** (only config, docs, skills): don't launch agents.
     Review the existing files inline, report "nothing substantive to
     review", and note missing basics (README, tests, `.gitignore`, CI)
     as Informational.
   - **Small repo** (one package or a handful of files): one inline pass
     or a single agent; no parallel split.
   - **Multi-subsystem repo:** launch parallel `general-purpose` agents,
     one per top-level subsystem (identify them from manifests and
     top-level directories; group small directories together; cap at
     about 5 agents).

   Each agent's prompt should:
   - State its exact scope (which directories/files, plus their tests
     and READMEs).
   - Name any recently changed areas worth re-checking with fresh eyes
     rather than trusting they're correct because they were recently
     reviewed (use `git log` to find them, if history exists).
   - Ask for, by category: correctness bugs (concrete failure scenario
     required, not "this could be a problem"), security-relevant
     concerns specific to that area, reuse/simplification opportunities,
     test-coverage gaps, and efficiency issues.
   - Require every claim to be verified against real, current source —
     quote file:line — rather than speculated. If something looks
     concerning but can't be confirmed, the agent should say what would
     be needed to confirm it rather than asserting it as a bug.
   - Explicitly permit "found nothing concerning here" as a valid,
     welcome answer for any category — padding with nitpicks is worse
     than a short list of real findings.

5. **Personal synthesis pass.** Before anything from the agents goes into
   the doc:
   - Cross-check every claim against real source yourself — especially
     anything that would land as Critical or High severity (private key/
     secret handling, auth bypass shapes, data-clobbering bugs). Read the
     actual file, don't relay an agent's claim unverified.
   - De-duplicate overlapping findings across agents.
   - Assign severity: Critical (remote/low-effort compromise of secrets,
     auth, or data integrity), High (real exploit path or data-loss bug,
     but needs more than trivial effort or a narrower precondition),
     Medium (real bug or gap, bounded impact), Low/Informational (minor
     or very-low-probability), Architecture/Doc Consistency (docs vs.
     code mismatches, stale references — not bugs), Simplification/
     Efficiency (not bugs, quality-of-code notes), Test Coverage Gaps
     (call out which Critical/High finding a gap directly hid, when
     applicable — this is often the most persuasive part of a finding).

6. **Update `docs/REPO_REVIEW.md` in place**:
   - Append a new `## Review History` line with the date, baseline
     results, and a one-line summary of what changed since last time
     (N fixed, M new, by severity). On a first run there is a single
     entry and no fixed counts.
   - Update re-verified findings' tags per step 3.
   - Add new findings under the right severity section, numbered
     continuing from the highest existing number in that section (don't
     renumber existing entries — stable references matter more than tidy
     sequential numbering).

7. **Report back concisely** — headline counts and anything newly
   Critical/High, plus a pointer to the doc. Don't re-dump the full
   findings into chat; the doc is now the durable copy.

## Verification

After writing, grep the doc for every file:line citation and spot-check a
handful directly against source to catch anything mistyped in transit from
an agent's report or your own notes into the file.

## Notes

- A nearly empty repo gets a short review. Say so plainly rather than
  padding with nitpicks.
