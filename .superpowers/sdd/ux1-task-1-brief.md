### Task 1: Backend â€” citation `text` field

**Files:**
- Modify: `backend/services/ai/chat_grounding.py:42-66` (`extract_citations`)
- Test: `backend/tests/test_chat_grounding.py` (append)

**Interfaces:**
- Consumes: existing `extract_citations(answer, chunks) -> (reply, citations)`; chunks carry `"text"`.
- Produces: each citation dict gains `"text": str` â€” whitespace-normalized single spaces, capped at **1500 chars**. Existing keys (`n, chunk_id, header, source, source_id, cwe_id`) unchanged. Frontend Task 8 renders `citation.text` in `CitationPanel`.

- [ ] **Step 1: Write the failing test** â€” append to `backend/tests/test_chat_grounding.py`:

```python
def test_extract_citations_includes_capped_normalized_text():
    long_text = "word " * 600  # 3000 chars
    answer, citations = extract_citations("Fixed [[1]] now.", [_chunk(1, text=long_text)])
    assert [c["n"] for c in citations] == [1]
    text = citations[0]["text"]
    assert len(text) <= 1500
    assert "  " not in text
    assert text.startswith("word word")


def test_extract_citations_text_empty_when_chunk_has_none():
    chunk = _chunk(1)
    chunk.pop("text")
    _, citations = extract_citations("See [[1]].", [chunk])
    assert citations[0]["text"] == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q`
Expected: FAIL â€” `KeyError: 'text'` (new assertions reference `citations[0]["text"]`, which does not exist yet).

- [ ] **Step 3: Implement** â€” in `extract_citations`, inside the `if 0 <= idx < len(chunks):` branch, add `"text"` to the dict (after `cwe_id`):

```python
                citations.append({
                    "n": n,
                    "chunk_id": chunk.get("chunk_id"),
                    "header": chunk.get("header"),
                    "source": chunk.get("source"),
                    "source_id": chunk.get("source_id"),
                    "cwe_id": chunk.get("cwe_id"),
                    "text": " ".join(str(chunk.get("text") or "").split())[:1500],
                })
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q`
Expected: PASS (all, including the 6 pre-existing tests â€” they assert per-key, not dict equality).

- [ ] **Step 5: Run the chat route tests for regressions**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py tests/test_chat_gateway.py tests/test_chat_stream.py -q`
Expected: PASS (citation dict growth is additive).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/chat_grounding.py backend/tests/test_chat_grounding.py
git commit -m "feat: citation text field for UX side-panel"
```

---

