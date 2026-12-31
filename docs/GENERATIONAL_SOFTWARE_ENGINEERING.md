# Generational Software Engineering

## Executive Summary

Generational Software Engineering is an AI-assisted development methodology that alternates between **greenfield regeneration** and **brownfield evolution**. Each major version is rebuilt from a clean codebase using the previous generation's architecture, prompts, and evaluation records as its starting knowledge. Minor versions evolve the current implementation through conventional feature development, fixes, and refinements.

The goal is not merely to rewrite software. It is to deliberately use the nondeterministic nature of AI interpretation to explore alternative architectures and implementations while preserving the project's intent and accumulated lessons. **Knowledge is inherited; source code is not.**

## Core Concepts

### Greenfield: Architectural Regeneration

A greenfield generation is a new major version, such as `v2.0.0` or `v3.0.0`. Its implementation starts fresh rather than being copied from the previous major version.

Inputs to regeneration include:

- The previous generation's architecture document.
- The prompts and design instructions used to guide development.
- An architectural evaluation covering successes, failures, trade-offs, and lessons.
- Current requirements, constraints, and acceptance criteria.

An AI development process reviews and reinterprets those inputs to bootstrap a new implementation. Different interpretations are welcome, but the resulting system must be evaluated against explicit requirements rather than assumed to be better simply because it is different.

### Brownfield: Incremental Evolution

Within a greenfield generation, development proceeds incrementally. Brownfield releases preserve and modify the existing implementation to:

- Add features and improve usability.
- Fix defects and improve reliability.
- Refine performance, security, and maintainability.
- Update the architecture and prompts as understanding improves.

These changes are represented by minor and patch releases, such as `v2.1.0` and `v2.1.1`.

## Development Lifecycle

1. **Bootstrap a generation.** Start a clean implementation from the prior generation's architecture, prompts, evaluations, and current requirements.
2. **Explore interpretations.** Let AI propose or implement architectural alternatives, documenting important decisions and assumptions.
3. **Validate the result.** Run functional, integration, regression, security, and performance checks appropriate to the project. Compare outcomes with the prior generation.
4. **Release a major version.** Tag the validated generation, for example `v2.0.0`.
5. **Evolve incrementally.** Develop features and fixes against the active codebase; each piece of work bumps the patch version, and minor releases are tagged.
6. **Capture learning.** Keep architecture, prompts, decisions, known limitations, and evaluation results current.
7. **Regenerate.** At the next major-version boundary, start clean again using the updated knowledge artifacts rather than copying the implementation.

Example release sequence:

`v1.0.0 → v1.1.0 → v1.2.0 → v2.0.0 → v2.1.0 → v3.0.0`

The transition from `v1.x` to `v2.0.0` is a greenfield regeneration. Changes within `v1.x` or `v2.x` are brownfield evolution.

## Git Strategy

| Branch or reference | Role |
| --- | --- |
| `funday` | The working branch: one commit per piece of work, each bumping the patch version. |
| `evolution` | Set as GitHub default branch. Brownfield development of the active generation: one squashed commit per minor release, tagged.  |
| `main` | GreenField history branch. One squashed commit per closed generation, tagged. It never receives a minor release.  |
| `experiment/*` | Optional isolated AI-generated architectural explorations. |
| `vMAJOR.MINOR.PATCH` tags | Immutable references to specific releases. |
| `skeleton` tag | The empty projects of the current generation, which closing a generation can reset to. |

Work is squashed from `funday` into `evolution` for each minor release. Closing a generation squashes `evolution` into `main` and starts the next major version on `funday`. Preserve earlier generations with Git tags and, if useful, archival branches. **Do not rely on branch names alone as version history.**

## Knowledge Artifacts

The following files are suggested; their exact names may be adapted to the project:

| Artifact | Purpose |
| --- | --- |
| `ARCHITECTURE.md` | System boundaries, components, interfaces, constraints, and design rationale. |
| `PROMPTS.md` | Reusable prompts, AI instructions, and intended development behaviors. |
| `EVALUATION.md` | What worked, what failed, metrics, regressions, and improvement opportunities. |
| `DECISIONS.md` | Important architectural decisions, alternatives, and reasons. |
| `REQUIREMENTS.md` | Functional expectations and acceptance criteria that survive regeneration. |

These artifacts should be versioned alongside code and frozen at each release tag so the inputs to a generation remain traceable.

## Principles

1. **Preserve intent, not implementation.** The requirements and design knowledge persist across generations; code is intentionally disposable at major-version boundaries.
2. **Treat AI variation as exploration.** Nondeterminism can reveal new approaches, but it is not itself evidence of improvement.
3. **Make decisions observable.** Record prompts, model/tool context where practical, assumptions, and significant architectural choices.
4. **Evaluate before promotion.** A regenerated system must meet explicit acceptance criteria and be compared with the previous generation.
5. **Keep brownfield work productive.** Not every improvement warrants a rewrite; incremental development remains the default within a generation.
6. **Protect continuity.** Plan for data migration, API compatibility, deployment, and rollback even when implementation code is discarded.

## Success Criteria

A new generation succeeds when it satisfies the required behaviors and offers demonstrable advantages, such as simpler architecture, improved maintainability, better performance, or clearer separation of concerns, without unacceptable regressions. If it does not, retain the prior generation and record the findings.

## In One Sentence

**Generational Software Engineering evolves a product incrementally within each generation, then periodically regenerates its implementation from accumulated architectural knowledge to explore new AI interpretations.**
