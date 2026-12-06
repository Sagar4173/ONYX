Phase 2 SDD - plan docs/superpowers/plans/2026-10-07-onyx-phase2-rag.md (no commits authorized)
Task 1: complete (uncommitted: requirements.txt+config.py+.env.example+tests/test_rag_config.py, suite 532, red verified)
Task 2: complete (knowledge_sources.py + 3 corpus JSON + README, suite 538, red verified)
Task 3: complete (embeddings.py, suite 545 = plan count corrected 544->545, red verified)
Task 4: complete (knowledge_store.py with title-FTS + cache-preserving reset, suite 552, red verified)
Task 5: complete (ingest.py, suite 560 = plan count corrected 559->560, red verified)
Task 6: complete (retrieval.py hybrid RRF, suite 568, red verified)
Task 7: complete (chat_grounding.py + route citations, suite 576, red verified)
Task 8: complete (prompts guidance section + ai_processor _lookup_guidance, suite 583, red verified)
Task 9: complete (evals/test_rag_golden.py 4 evals green first run, evals 32, suite 583 unaffected)
Task 10: steps 1-6 verified (suite 583, evals 32, imports ok, reqs diff 1 line, seams intact, CLI smoke 47 chunks); reviewer dispatched
Reviewer round 1: 1 HIGH + 5 MED + 5 LOW + 6 NIT; remediated HIGH-1 (FTS OR-fallback), MED-2/3/4/5 (wiring tests, visible-count citation bound, lane+query timeouts, ingest Phase-A/B reorder), LOW-6/7/9/10 (read excepts, exists guards, lazy sqlite-vec, try coverage), NITs (strip out-of-range markers, dead code, plan doc path); suite now 591, evals 34
Reviewer round 2: APPROVE WITH CONCERNS; NEW-1 (vec0-unavailable ingest crash) fixed via add_chunks use_vec probe + tolerant reset DROP + meta dim gated on has_vectors + 2 new tests (mocked sqlite_vec absence, fresh + previously-vectorized). Seam tightened: _call_ai_chat knowledge now keyword-only per plan. Suites now 593/34.
Accepted findings + rationale (per plan Task 10 Step 7):
- No stopword list in build_fts_query: OR-fallback + bm25 ranking already restored realistic-query recall (reviewer probes: 12/15 NL queries + 14/14 guidance strings hit; 3 misses are zero-token-overlap lexical gaps that the vector lane covers once embeddings are configured); a stopword table would risk golden-query drift for no correctness gain.
- No read-side schema_version validation: single-version corpus shipped by this plan; gate to be added together with the first real schema migration (v2).
- rule_id kept in _lookup_guidance query keys: .get() is safe and forward-compatible with rule-template dicts; harmless for findings that lack it.
- _LANE_TIMEOUT_S has no direct unit test: same asyncio.wait_for mechanism as the tested _QUERY_TIMEOUT_S; lane timeout exercised by the same hang pattern.
- Empty-section guard (round-1 NIT): FIXED at routes/ai_chat.py (double guard if knowledge: + if knowledge_text:) - round-2 reviewer could not locate because it lives in the route, not in chunk_doc/format_context.
- Residual LOW: in a vec0-missing rebuild of a previously-vectorized db, DROP chunks_vec fails and a stale vec table may remain; reads degrade safely (has_vectors/search_vec swallow) and FTS is unaffected; full cleanup requires the sqlite-vec module. Covered by test_rebuild_with_vec0_unavailable_preserves_live_db.
- Verification gaps (offline/$0 scope, undecidable here): real Gemini/Ollama embedding providers never exercised; --cwe-xml parse only against synthetic XML; live hybrid retrieve() with configured vectors untested (evals are FTS-only by design); _LANE_TIMEOUT_S under real sockets simulated only.
- Environment notes: %TEMP%\onyx-knowledge-smoke.db left in place (shell deletion denied by permission rules - safe to delete manually); backend/data/knowledge.db replaced by an offline FTS-only ingest build so chat grounding works without network.
