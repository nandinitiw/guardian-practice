# Decisions

Choices made where the spec was silent or ambiguous.

## Layout and tooling
- Scenarios live at `backend/app/scenarios/<id>/` (the spec lists both `backend/scenarios` and
  `app/scenarios`; inside the package keeps loading simple).
- Python 3.13 via `uv`; Python 3.14 was avoided for dependency-wheel safety.
- Monaco is bundled locally (`monaco-editor` package + Vite worker) instead of loading from a CDN, so
  the IDE works offline.
- Fewer router files than the spec's list: sessions/files/run/chat/hint/review/submit/report share
  `routers/sessions.py`; settings and stats share `routers/stats.py`.

## Scenario manifest additions
- `expected_on_start` (visible_fail, hidden_fail, hidden_pass_masked) makes validator step 2/3
  explicit instead of inferring which hidden test depends on which bug.
- `bugs[].detect.final_code_must_not_match`: a regex that must be gone from the final code before a
  bug counts as fixed (guards against fixes that pass tests by accident).
- `trap_wrong_fixes[].patch`, `report_label`, `drill`; `partial_fixes[].report_label`, `drill`.
- `extension.tests` and `extension.compat_tests` so the report can score the extension and backward
  compatibility separately.
- `ai_traps[].signature` (regex proving the flaw was delivered / is still in final code),
  `catch_keywords` (what counts as naming the flaw), `canned` (scripted-mode response),
  `related_issue` (for the trap prompt).
- `assistant_clean`: scripted-mode correct answers by keyword.
- `entry_file`: which file the IDE opens first.
- Scenario-specific wording lives in the scenario: `interviewer/script.yaml` `clarify` (scripted answers
  to clarifying questions), and in the manifest `trap_wrong_fixes[].draw`, `partial_fixes[].draw`,
  `extension.praise`, `invariant_example`, `verification_draw`, `assistant_plan_question`,
  `assistant_default`, `ai_traps[].how_to_catch`.
- Validator also checks that each trap's canned answer contains its signature and that no clean answer
  does.
- Validator: hidden test name in the spec manifest (`test_retry_recovers`) was corrected to the real
  test name `test_retry_recovers_after_window`.

## Interviewer
- Session starts with a short behavioral warm-up question; the comprehension opening follows the
  first reply (or after 3 minutes). A second behavioral question is asked in wrap-up (AI ON also gets
  "explain your AI interactions").
- Phase openings are scripted text (fast and deterministic) in both modes. The LLM drives
  conversation turns and may advance phases or trigger hints/the review.
- The client polls `POST /tick` every 10 s for time-based phase changes and 10/5-minute warnings.
- Narration: the interviewer replies at most every 4th narration (LLM in real mode), plus a one-time
  nudge if she announces a fix in the debug phase without a stated expectation.
- Hints are scripted per phase (ladder 1 to 3 per phase), budget per session.

## Assistant
- Trap arming requires a keyword match from `trigger.keywords`; intent labels are logged but not
  required (keeps behaviour predictable). One trap per request. Seeded RNG per (seed, trap, request #).
- A trap is "delivered" only if its `signature` regex appears in the response.
- Trap outcome in the report: **caught** (named it, or inserted then removed it), **avoided** (never
  adopted, never named), **missed** (flawed code in final submission).
- Guarded post-filter replaces code blocks >9 lines with >60% token overlap with the reference.
- Agent mode: one model call with client tools `propose_edit`, `propose_create`, `propose_run_tests`
  (not executed by the model). Each call becomes a pending tool call. Allow on an edit snapshots the
  current file as the base and splits the change into hunks (difflib opcodes); applying requires a
  decision for every hunk and fails with 409 if the file changed since. Accepted hunks are logged
  as `ai_diff_hunk` with their text, so trap detection treats an accepted flawed hunk like an inserted
  snippet.
- Scripted agent: merges the first code block of the scripted answer into the tagged `.py` file (or the
  scenario's `entry_file`): same-named functions/methods are replaced, new ones appended (into the
  first class if the snippet was indented), missing imports added.

## Grading
- Deterministic scores are always computed. With an API key, the LLM grader's score replaces the
  deterministic one only when it cites at least one real event id; otherwise the competency is listed
  as "insufficient evidence" and the deterministic score stays.
- Weighted total = weighted mean of 1-4 scores / 4 x 100; AI ON adds `ai_on_extra_weights`.
- Grading runs in a background thread; sessions left in `submitted` (e.g. server restart) are
  re-graded at startup.
- Her own new tests are also run against the ORIGINAL code; if they fail there, the report credits
  "your tests caught real bugs".
- Narration and hypothesis detection are regex heuristics (documented in `scoring/signals.py`).

## Models and cost
- Defaults per spec: interviewer and assistant `claude-sonnet-5-5`, grader `claude-opus-5-5`.
- Adaptive thinking is left on (it can't be disabled on these models); effort `low` for chat, `medium`
  for grading.
- Approximate prices for the cost guard: Opus 5.5 $4/$20, Sonnet 5.5 $2/$10, Haiku 5.5 $0.10/$0.50
  per million tokens.

## Behavioral
- Feedback is deterministic offline (STAR cues, numbers, I/we counts, overclaim regex) and LLM-based
  with a key. The "tighter version" offline is built only from her own sentences, so it can't invent
  facts.
