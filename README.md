# Guardian Practice

A local, single-user simulator for PANW-style technical interviews: a HackerRank-like IDE on a legacy
codebase, a live interviewer, an optional (and deliberately fallible) AI assistant, a mid-session
AI-code review, behavioral questions, and an evidence-linked report.

## Setup and run

Requirements: Python 3.11+ (uses `uv` if present), Node 18+.

```bash
make setup     # venv + backend deps, npm install, copies .env.example to .env
make dev       # backend on :8000, app on http://localhost:5173
```

Optional: put your key in `.env` as `ANTHROPIC_API_KEY=...` for the real interviewer, assistant, and
grader. With no key everything still works in **scripted mode** (canned interviewer lines, a
deterministic assistant that still plants flaws, deterministic grading).

Other commands:

```bash
make test       # scenario validator + backend pytest + frontend typecheck + Vitest
make validate   # python -m app.scenarios.validate [<id>]
make seed       # create the DB and check scenarios / drill items load
make build      # production build of the frontend
```

## What's in it

- **Full session (AI OFF / AI ON)**: four scenarios, each with planted bugs, a plausible wrong fix the
  report names, a backward-compatible extension, three planted AI flaws, and an AI-suggested feature to
  review.
  - `rate_limiter`: two bugs that mask each other, then `retry_after`.
  - `audit_export`: a failing authorization test, then the rest of the rules (SQL injection, path
    traversal, secrets in logs); then JSON Lines without breaking CSV callers.
  - `orders_legacy`: oversell from duplicate SKU lines, non-atomic stock updates, cancel not
    restocking; then an idempotency key and a `currency` field without breaking positional callers.
  - `dup_charges_incident`: read an incident log, find why customers were charged twice (no stable
    idempotency key on retries) and why declines were retried; then `find_duplicate_charges` for refunds. File tree, Monaco editor with tabs and
  a diff-vs-start view, Run tests / Run file, timer and phases, narration box ("think out loud"),
  interviewer chat with a 3-level hint ladder, problem statement, scratchpad ("Draw this"), private
  notes, autosave every 5 s. Hidden tests run on submit; auto-submit at 0:00.
- **AI assistant (AI ON)**: Plan, Ask, and **Agent** modes. Agent proposals appear as pending tool
  calls (Allow / Cancel); an allowed edit shows each hunk for Accept / Reject, and nothing applies
  until you decide every hunk. Also guarded/unguarded, context tags (`@problem-statement`,
  `@file:…`, `@tests`, `@selection`), context meter, model dropdown, Insert into editor, Stop.
  Untagged prompts really do get less context. Planted flaws (`off` / `realistic` ~40% /
  `adversarial`, seeded) are delivered without warning; asking a pointed, correct question gets an
  honest correction.
- **Pause-and-review**: at the review phase (or early on request) the interviewer interrupts and you
  fill a findings table (issue, location, severity, impact, test, fix). AI OFF shows it as a
  hypothetical AI-generated snippet.
- **Report**: weighted score, radar and bars, timeline (click to jump to the transcript), what went
  well / what to improve with bold key phrases, "Draw this" callouts, bugs fixed / wrong-fix and
  partial-fix detection, planted-flaw table (caught / avoided / missed), review vs ground truth with
  the exact tests you could have written, your diff and the reference diff, hidden tests, transcript,
  Markdown export, next drills.
- **Code Review Drill**: 14 snippets covering SQLi, command injection, path traversal, IDOR, secrets in
  logs, fail-open, races, TLS off, hallucinated APIs, pickle, JWT, SSRF, unbounded resources, and
  compliance. Timer, per-class hit rate, missed items come back sooner.
- **Behavioral**: 25 questions by theme, a 2-minute timer, optional mic (Web Speech API), feedback on
  STAR structure, specificity, "I" vs "we", and **overclaiming flags**. Story bank stores only what you
  type; the app never invents facts.
- **Dashboard / History / Settings**: countdown (default PANW onsite Wed 11/11), focus areas from the
  first mock, last scorecard, streak, competency trend, theme toggle (navy dark / blush light).

## Known limitations (honest list)

- **Scenario Factory is not built** (generating new scenarios with the LLM). All four seed scenarios
  are authored by hand and pass the validator.
- **Agent mode is one-shot**: the assistant proposes edits and a test run in a single turn; it does
  not see the results and keep going. In scripted mode, edits come from merging the answer's code
  snippet into the target file. Inline completions are not built.
- **Scripted mode is limited.** Without an API key the interviewer answers a fixed set of clarifying
  questions and otherwise uses scripted probes; it can't truly follow your reasoning. The scripted
  assistant needs at least one context tag to give code. Plan-mode traps are not modeled.
- **Matching is keyword-based offline.** Review and drill findings are matched to ground truth by
  keywords; a correct finding worded unusually can be missed (it shows under "not matched"). With a
  key, the LLM grader adds judgement on scores and coaching, but review matching stays deterministic.
- **Narration analysis is heuristic** (regexes for "I expect", "because", "invariant", etc.).
- **The sandbox is not a security boundary.** Code runs as your user in a temp dir with a timeout,
  CPU/file-size rlimits, and a stripped environment (the API key is never passed). Only run code you
  wrote. Use Docker if you want isolation (no Dockerfile yet).
- Cost guard uses approximate list prices; it falls back to scripted mode at `MAX_SESSION_USD`.
- No mobile layout. Best on a laptop screen at 1280px+.

See `docs/DECISIONS.md` for choices made where the spec was silent.
