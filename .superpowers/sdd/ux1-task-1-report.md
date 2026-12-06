# Task 1 Report — Backend: citation `text` field

**Status:** DONE
**Commit:** `a07c343` — feat: citation text field for UX side-panel

## What I implemented

Added an additive `"text"` key to each citation dict in `extract_citations` (backend/services/ai/chat_grounding.py:62), after `cwe_id`:

```python
"text": " ".join(str(chunk.get("text") or "").split())[:1500],
```

- Whitespace-normalized (single spaces) via `split()`/`join`, capped at 1500 chars.
- Handles `None`/missing chunk text via `chunk.get("text") or ""` → `""`.
- Existing keys (`n, chunk_id, header, source, source_id, cwe_id`) unchanged; change is purely additive.
- Normalization pattern mirrors the existing one in `format_context` (line 24).

Appended the brief's two tests verbatim to `backend/tests/test_chat_grounding.py`:
- `test_extract_citations_includes_capped_normalized_text` — long 3000-char text capped ≤1500, no double spaces, starts with "word word".
- `test_extract_citations_text_empty_when_chunk_has_none` — missing chunk text → `""`.

## TDD Evidence

### RED (Step 2)

Command (workdir `E:\Projects\ONYX\backend`):
```
& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q
```

Failing output (excerpt):
```
tests\test_chat_grounding.py ......FF                                    [100%]
...
tests\test_chat_grounding.py:72: in test_extract_citations_includes_capped_normalized_text
    text = citations[0]["text"]
E   KeyError: 'text'
tests\test_chat_grounding.py:82: in test_extract_citations_text_empty_when_chunk_has_none
    assert citations[0]["text"] == ""
E   KeyError: 'text'
========================= 2 failed, 6 passed in 3.79s =========================
```

Expected failure mode confirmed: both new tests fail with `KeyError: 'text'` because the `"text"` key did not exist yet; 6 pre-existing tests still pass.

### GREEN (Step 4)

Command (same):
```
& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q
```

Output:
```
tests\test_chat_grounding.py ........                                    [100%]
============================== 8 passed in 1.72s ==============================
```

All 8 pass: 6 pre-existing (assert per-key, not dict equality — unaffected) + 2 new.

## Regression run (Step 5)

Command:
```
& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py tests/test_chat_gateway.py tests/test_chat_stream.py -q
```

Output:
```
tests\test_chat_grounding.py ........                                    [ 29%]
tests\test_chat_gateway.py ........                                      [ 59%]
tests\test_chat_stream.py ...........                                    [100%]
============================== 27 passed in 3.89s ==============================
```

No regressions — citation dict growth is additive; chat gateway/stream routes unaffected.

## Files changed

- `backend/services/ai/chat_grounding.py` (+1 line)
- `backend/tests/test_chat_grounding.py` (+17 lines)

Commit `a07c343` (2 files changed, 18 insertions). Only these two files staged; unrelated dirty files in the worktree were left untouched.

## Self-review findings

- **Completeness:** Implementation and tests match the brief verbatim; all 6 brief steps executed in order.
- **Quality:** Change is minimal and additive; normalization logic reuses the established `split()`/`join` pattern from `format_context`; `or ""` guards `None` text.
- **Discipline:** TDD order respected (RED before GREEN); only the two task files committed with the exact brief message; no push.
- **Testing:** RED verified (KeyError: 'text' as predicted), GREEN verified (8/8), regression verified (27/27).
- No issues found. No concerns.

## Issues or concerns

None.
