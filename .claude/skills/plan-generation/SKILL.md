---
name: plan-generation
description: 'Plan a new generation of this repository from the documents in docs/. Reviews them, checks them against the repository, breaks the build into ordered steps with the potential issues and proposed changes for each, and waits for the user to review the plan before anything changes. Use when the user asks to plan, initialize, bootstrap or rebuild a generation, or to turn the docs into an implementation plan, even if they do not say "generation". Not for planning one feature or fix inside the current generation.'
---

# Plan a new generation

Turns the documents in `docs/` into a build plan for the next implementation and gets it reviewed before anything
is built. The method is in `docs/GENERATIONAL_SOFTWARE_ENGINEERING.md`: knowledge is inherited, source code is not.

**Planning changes nothing:** no file, commit, branch, dependency, installed tool or user data. If plan mode is
available, enter it first and present the plan through it. Text the user adds after the skill's name is a
requirement for this generation; carry it into the plan.

## 1. Review the documents

Read all of `docs/` before planning.

| Document | Take from it |
| --- | --- |
| `ARCHITECTURE.md`, `IMPLEMENTATION_PROMPTS.md` | What to build, and the order it was built in |
| `REQUIREMENTS.md`, `DECISIONS.md` | What was asked and settled. It stays in force unless the user changes it |
| `EVALUATION.md`, `REPO_REVIEW.md` | What failed and what is still open. Each point becomes a requirement, a step, or a stated choice to leave it |
| `GENERATIONAL_SOFTWARE_ENGINEERING.md` | The method, branches and releases |

`docs/inherited/` holds the generation before. Use it where the live documents are silent; it is history, not the
specification. Report a missing document rather than guessing what it said.

## 2. Check the documents against the repository

Documents drift, and a plan made from them alone inherits their errors. All of this is read-only.

- **Where the repository stands.** Branch, status, tags and history. Is the commit each generated document is
  stamped with here? Do the project folders hold code, or empty skeletons? If they hold code, say so in the plan
  and ask what should happen to it.
- **What the documents name.** Do the files, scripts and skills exist? Read the commit and release skills and ask
  whether they work on the repository as it will be: empty projects, the first release of a major, a missing tag.
- **Licences.** Check each dependency's licence against the repository's. Look up current versions and licences in
  the package registry, not from memory.
- **Tools.** Compare the runtimes on this machine with what the documents require.
- **Data from an earlier generation.** Find where the apps keep data and whether any is on this machine, without
  reading it. Plan a backup before new code can touch it, a throwaway data location for every run of the new code
  (`--help` too, which can create folders), and a trial on a copy before real use.
- **What the documents leave out**, such as formats on disk, shapes of answers and behaviour on failure. These are
  questions for the user.

## 3. Break the build into steps

- Each step builds, passes its checks and is small enough to review in one sitting.
- Order by dependency. Then read each step asking what it needs that a later step creates (a constant, a type, a
  command, the thing a test tests) and move it.
- **Step 0 prepares the generation, with no product code:** copy the live `ARCHITECTURE.md` and
  `IMPLEMENTATION_PROMPTS.md` over `docs/inherited/`; write this generation's `REQUIREMENTS.md`, with acceptance
  boxes for every step, and `DECISIONS.md`; fix what section 2 found broken. The copy must come first, because
  `/reverse-engineer-repo` rewrites the live documents from code alone, so whatever is not built yet drops out.
- Rehearse a release in a throwaway clone once the first few steps exist. A first run at the end leaves no time to
  mend the release tools.
- The last step evaluates and releases: write `EVALUATION.md` against the requirements and run `/review-repo`;
  commit; run `/reverse-engineer-repo` on a clean tree; commit; `/squash-funday-to-evolution`. The user pushes.

## 4. Show the plan and wait

Present it in this order:

1. **Context:** what is being built and from what, and what was checked and what only read.
2. **Open decisions:** a table, with your recommendation for each. Licence, starting version, names, platforms,
   scope, changes to the specification, and what happens to existing code and records.
3. **Every step**, in this shape. Where a step has no issue, say so rather than inventing one.

   ```markdown
   ## Step <n>: <name>
   **Build:** <what exists afterwards>

   | Potential issue | Proposed change |
   | --- | --- |
   | <what could go wrong, and why> | <what to do about it> |

   **Done when:** <checks that can be observed>
   ```

4. **Files** to be added or changed, and **how** the result will be verified.

Then stop. The user may reorder, strike, add or change; revise, and show what changed. Building starts only when
they say so.

## 5. After approval, one step at a time

- Build a step when asked for it. Run its checks, show what changed and what was not verified, record any
  departure from the documents in `DECISIONS.md`, then stop for review.
- Say when a check used a stand-in, such as a faked password check or editor, and name the real check the user can
  do. Tick a box in `REQUIREMENTS.md` only for what was checked.
- The ticked boxes are the record of where the build is, so a new session reads them first.
- Commit only when asked, with `/commit-funday-session`. Never push.
