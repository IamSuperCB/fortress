---
name: save-session-memories
description: 'Review the current conversation and persist anything worth remembering across sessions (project decisions, confirmed feedback, temporary/risky states) to the memory system. Use when the user asks to save/remember session memories, wrap up, or invokes this skill directly.'
---

# Save Session Memories

Review this conversation and persist what's actually worth carrying into future
sessions — using the memory system already described in your system prompt (types,
file format, MEMORY.md index, when to save/update vs skip). This skill is just the
trigger; the rules for *what* and *how* to save are the ones you already follow.

As a reminder of what to look for in this pass specifically:

1. **Decisions and their "why"** that aren't recoverable by reading the code — e.g. "we
   built X this way instead of the obvious way because Y." If the reasoning only exists
   in this conversation, it's a strong candidate.
2. **Confirmed feedback** — corrections the user gave, or approaches they explicitly
   approved after seeing a tradeoff. Both count, not just corrections.
3. **Temporary or risky states** left in the codebase on purpose (disabled checks,
   known-incomplete features, deliberate shortcuts) — these are easy to forget or
   mistake for accidents in a later session if not written down.
4. **Anything the user directly said to remember**, even in passing.

Explicitly skip: code patterns/architecture derivable by reading the current files,
anything already fully captured in a README or code comment, git history, ephemeral
task state, and anything trivial or already covered by an existing memory (check
before writing a new one — update in place if a close match exists instead of
duplicating).

Before finishing:
- Check for existing memory files covering the same ground and update rather than
  duplicate.
- Update `MEMORY.md`'s index for anything new or changed.
- Report back concisely: what got saved (or updated), in one line each — not the full
  memory content restated.

If, after review, there's genuinely nothing new worth persisting, say so plainly rather
than saving something thin just to have written something.
