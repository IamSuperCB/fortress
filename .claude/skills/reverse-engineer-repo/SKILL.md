---
name: reverse-engineer-repo
description: Regenerate docs/ARCHITECTURE.md and docs/IMPLEMENTATION_PROMPTS.md from scratch by reverse-engineering the current repo state, overwriting the existing docs in place. Use when asked to "reverse engineer the repo", "regenerate the architecture doc", "refresh the implementation prompts", or when the existing architecture docs are suspected stale/scoped to an old subsystem.
---

# Reverse-engineer the repo into fresh architecture docs

Produces `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md`
describing the **whole current repository**, written only from what
the source actually shows today — never by editing or rephrasing
whatever architecture docs already exist. The two live files are
overwritten in place; git history is the record of earlier versions.

This skill is repo-agnostic: it works in a repo that has no prior docs
(first run) as well as one that has been regenerated many times. Never
commit as part of this skill; leave changes for the user to review.

## Steps

1. **Do not read any prior `ARCHITECTURE.md`/`IMPLEMENTATION_PROMPTS.md`
   (the live files, their git history or any copy of them) while writing
   the new ones.** That's the entire point: stale framing, stale scope,
   and stale claims don't get a chance to leak into the new docs. The
   only valid inputs are: current source, current READMEs, current
   tests, and (for ordering hints only, never content) `git log
   --diff-filter=A --name-only` on the relevant paths. The existing
   files are overwritten with the newly written text, not edited.

2. **Survey the repo fresh.** Discover every deployable unit /
   subpackage from the tree itself (package manifests such as
   `pyproject.toml`/`package.json`/`go.mod`/`Cargo.toml`, top-level
   directories, Dockerfiles/compose files, CI config, entry points).
   For each: read its current README — including nested READMEs at any
   depth, not only the top-level one — plus its key entry-point
   source, quoting real function signatures / config field names /
   status codes / env vars directly rather than trusting memory.

3. **Write `docs/ARCHITECTURE.md`** — whole-repo, organized by
   subsystem. Include each of the following that applies to this repo
   (omit what doesn't exist rather than inventing it):
   - component map, with a diagram (a fenced ```mermaid flowchart, so it renders in the
     editor and on GitHub; not ASCII boxes)
   - auth/security model
   - a deep-dive section per subsystem
   - configuration and persistence
   - the shape of every settings document, response body and file the code writes to disk: each
     field with its type and default, and what a missing or `null` one means. A rebuild that has
     to guess these can't read old data
   - deployment topology
   - sequence diagrams for the key flows (fenced ```mermaid `sequenceDiagram` blocks)
   - full CLI command trees
   - known gaps

   Depth per subsystem should roughly match what that subsystem's own
   README already provides — this doc is the cross-subsystem
   synthesis, not a replacement for those READMEs. Prefer a stable
   top-level section order (see step 6).

   Directly under the title, put the stamp line `Generated from commit
   <short hash> on <date>.` (`git rev-parse --short HEAD`, `date +%F`): the
   commit the docs were written against. The release skills
   (`/squash-funday-to-evolution`) read it to check the docs
   are not older than the code: after the stamped commit only `docs/**` and the
   project's version in the version files may change. Run this skill on a clean
   tree (the docs themselves may be dirty) so the stamp is true; if other files
   are uncommitted, say so in the report, because the stamp then describes `HEAD`
   and the squash will reject the docs until they are regenerated.

4. **Write `docs/IMPLEMENTATION_PROMPTS.md`** — a numbered sequence of
   prose prompts (one dependency-ordered build step each, with a
   `Deliverables:` list) that, followed from an empty repo, would
   plausibly produce what exists today. Infer the ordering from the
   subsystems' actual dependencies on each other (e.g. shared
   libraries before their consumers, config/schema before the
   services that use it, backend before frontend) and, if the repo has
   meaningful history, from `git log --diff-filter=A --name-only
   --reverse -- <paths>` (`--reverse` gives oldest first; default is
   newest-first) as a sanity check, not from any old prompts file's
   text. It carries the same `Generated from commit <short hash> on <date>.`
   line under its title (the hash is `HEAD`, as in step 3).

5. **Path-level cross-reference cleanup.** Only needed if a doc's
   filename or location changed this run (not when the two standard
   paths are simply rewritten). Check:

   ```bash
   grep -rIl "ARCHITECTURE.md\|IMPLEMENTATION_PROMPTS.md" . \
     --exclude-dir=.git --exclude-dir=node_modules
   ```

   Any source file or README citing a doc by a path that no longer
   exists needs its citation redirected to the new path or an
   already-accurate in-tree README. Don't leave a citation pointing at
   a dead path.

6. **Section-number drift check.** Matters on every run when anything
   cites the docs by section: filenames stay the same across
   regenerations, but a fresh rewrite can reorder or renumber internal
   sections, so a citation like "see docs/ARCHITECTURE.md §7.4"
   silently goes stale. After writing the new docs:

   ```bash
   grep -rIn "ARCHITECTURE.md *§\|IMPLEMENTATION_PROMPTS.md" . \
     --exclude-dir=.git --exclude-dir=node_modules
   ```

   For each hit (skip if there are none), open the cited section or
   prompt number in the doc you just wrote and confirm it covers the
   claim being cited — not just that the number exists, but that it's
   the *right* content. Fix any citation whose target moved.

7. **Verification pass.** Grep the two new docs for every quoted
   signature, status code, config field, and env var name, and confirm
   each one still matches current source exactly. Fix any mismatch
   before calling this done.

## Notes

- If the repo is nearly empty, document only what exists and list the
  missing pieces under "Known gaps"; don't invent subsystems.

## What this skill is not

No driver script, no app to launch — this is a documentation-authoring
workflow. All the "verification" here is grep-against-source, run
directly via Bash; there's nothing interactive to drive.
