# Evaluation of this generation

Judged on 2026-12-26 against [`REQUIREMENTS.md`](REQUIREMENTS.md), before `v0.1.0`: first at `e494da9` (version
0.0.11), then with the fixes for eight findings of that review, made on top of it. Step 12 was completed after the
release, on `v0.1.0` itself.
Finding numbers (H1, M1, …) are those of [`REPO_REVIEW.md`](REPO_REVIEW.md).

## Verdict

Everything planned for `v0.1.0` is built and the two apps work together. The release review found one High and
several Medium faults that could lose or alter data, bring deleted patient data back or stop an archive's queries;
those are fixed and tested (H1, M1, M2, M3, M11), as are the refusal of an old setting (M5) and two faults of the
release tools (M14, M15). Still open are nine Medium findings,
in sign-in (M6 to M8), the listener under idle connections (M4), the web UI (M9, M10, M12, M13) and one repo skill
(M16), and 26 Low ones.

## Against the requirements

| Step | Result | Where it falls short |
| --- | --- | --- |
| Every step | Met, with exceptions | Some failures are tracebacks, not one line (L2, L3). Some secret shapes are not redacted (L6). Log lines can be forged (M6) |
| 1 Skeletons | Met | |
| 2 Library core | Met, with an exception | Profiles differing only in case can be made at the same moment (L1) |
| 3 Command line | Met | |
| 4 Server and sign-in | **Not fully verified** | Microsoft sign-in has never met a real tenant. M6 to M8 |
| 5 Read-only routes, UI serving | Met, with an exception | L6 |
| 6 Notes | Met, with an exception | A failed owner record leaves a shared note unowned (L12) |
| 7 Archive and conversion | Met | M3, which broke "`move` deletes only what the destination holds", is fixed |
| 8 SCU and SCP | Met | M4 |
| 9 Hosting and web routes | Met | |
| 10 Web UI | Met, with exceptions | Unsaved text can still be lost (L16, L17) |
| 11 Workbench, Rich editor, Chromium | Met | M9, M10 and M12 are defects its criteria did not cover |
| 12 Release | Met | See below |

### Step 12

- **Both apps side by side on a fresh data folder: passed.** First with two stand-ins: in headless Chrome each app
  signed in (stand-in password), made, edited, saved and reloaded a note, and showed its listener. Echo, store
  each way, find and get worked, with pixels identical to those sent. Note files were owner-only, the logs held no
  error, and the pages asked no outside server. The Workbench panel showed both servers, run against a stand-in
  for VS Code. Run again after the fixes, with the same result. H1 and M11 were also checked there in headless Chrome.
- **Then by hand on `v0.1.0`, with nothing standing in.** On a new data folder, each app's listener received an
  instance from the other, sent from the command line, with identical pixels. Both apps were signed in to with the
  account's real password. A note was made and edited in `multitude`, which also showed its owner-only pages;
  `solitude` showed its listener page; and the Workbench 0.1.0 sidebar was opened in VS Code. No problem was seen,
  and neither server logged an error.
- **Release rehearsed** in a throwaway clone: 0.0.11 to 0.1.0, tag `v0.1.0`, `main` untouched. It used
  placeholder stamps in the two generated docs; the real release stops until they are regenerated.
  Rehearsed again with the new release scripts: `funday` to `evolution`, then `evolution` to `main`. The docs check
  passed after a version-only bump of the real version files and failed after a README change.
- **Secret scan** of `evolution..funday`: 8 hits, all made-up values in test files.
- **Released.** `v0.1.0` (`497f748`) is tagged on `evolution` and pushed. `main` was not touched.

## Metrics

| | |
| --- | --- |
| Time | 2026-12-24 to 2026-12-26, 15 commits before the release squash |
| Tests | 1360: Python 1241, `react` 68, `workbench` 50, `chromium` 1 (1326 at the review) |
| Python coverage | 99% of 5404 statements; 1078 branches, 35 partly covered |
| Lines of source at `e494da9` (tests among them) | `python/src` 9538, plus 10199 in `python/tests`; `react/src` 3964 (636); `workbench/src` 2706 (792); `chromium/src` 24 (13) |
| Archive of 10,000 instances | A query naming a patient 0.2 s; reading every file 2.4 s; one store 0.2 s (E3) |
| Requirement boxes | 56 of 57 ticked; open: step 4 sign-in |
| Release review | 0 Critical, 1 High, 16 Medium, 26 Low; since then the High and 7 Medium fixed |

## What worked

- Stopping after each step: reviews found faults before the commit, such as CRLF notes being damaged and two
  quick pastes losing a link.
- Trying a library before trusting it. This caught one silent connection stalling the DICOM listener, library
  logs quoting patient values, codecs dropping overlay bits, and an editor component fetching pictures from other
  sites.
- Trying a copy of the old data folder, which showed a settings document that would have been refused.
- Recording decisions as they were made, so the review could tell a choice from a mistake.

## What failed

- **High coverage hid real faults.** The review found 17 High and Medium ones behind 99% and 1326 tests, mostly
  where two things happen at once, or in `.tsx` files that no test loads.
- **Checks reached the real system.** A `--help` run and a test fixture each reached the real data folder, and one
  throwaway script made a real PAM attempt. Set a throwaway `XDG_DATA_HOME` for every run, `--help` included.
- **The inherited docs left shapes and formats out.** Several response and document shapes had to be chosen again,
  and compatibility with old data could only be found by trial.
- **The release tools were first run at the end**, and had gaps of their own (M14, M15).

## Regressions from the earlier generation

No side-by-side comparison with its code was made. Known differences:

- The Rich editor has only the formatting bar, link pop-up, lists and tables, by choice.
- In `multitude`, settings, paths, config and registered note folders answer only the server's own account, by
  choice.
- The Workbench's version is lower than the earlier one, so installing over it needs `--force`.
- Its owner records, registered keys and DICOM archives have not been tried: the copy held none.

## Improvement opportunities

1. Have `/reverse-engineer-repo` record the shape of each config document, response and file on disk.
2. Test the UI's components, not only its helpers.
3. Test what happens when two things overlap: delete during a store, a re-send during a move.
4. Put what a skill runs into scripts that have tests.
5. Rehearse a release after the first few steps, not only at the last.
6. `install-ubuntu.sh --check` reports the Python packages missing after every version bump.
