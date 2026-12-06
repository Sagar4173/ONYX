## Commits
a07c343 feat: citation text field for UX side-panel

## Diff stat
 backend/services/ai/chat_grounding.py |  1 +
 backend/tests/test_chat_grounding.py  | 17 +++++++++++++++++
 2 files changed, 18 insertions(+)

## Full diff (U10)
diff --git a/backend/services/ai/chat_grounding.py b/backend/services/ai/chat_grounding.py
index 060e084..8d9017c 100644
--- a/backend/services/ai/chat_grounding.py
+++ b/backend/services/ai/chat_grounding.py
@@ -52,15 +52,16 @@ def extract_citations(
             if n not in seen:
                 seen.add(n)
                 chunk = chunks[idx]
                 citations.append({
                     "n": n,
                     "chunk_id": chunk.get("chunk_id"),
                     "header": chunk.get("header"),
                     "source": chunk.get("source"),
                     "source_id": chunk.get("source_id"),
                     "cwe_id": chunk.get("cwe_id"),
+                    "text": " ".join(str(chunk.get("text") or "").split())[:1500],
                 })
             return f"[{n}]"
         return ""  # out-of-range marker: drop, never show a dangling [n]
 
     return CITATION_RE.sub(_collect, answer or ""), citations
diff --git a/backend/tests/test_chat_grounding.py b/backend/tests/test_chat_grounding.py
index dac500e..6c87cc9 100644
--- a/backend/tests/test_chat_grounding.py
+++ b/backend/tests/test_chat_grounding.py
@@ -56,10 +56,27 @@ def test_extract_citations_ignores_out_of_range_markers():
     assert "[[9]]" not in answer
     assert "[9]" not in answer and "[0]" not in answer
     assert "See" in answer and "." in answer
     assert citations == []
 
 
 def test_extract_citations_no_markers_returns_unchanged():
     answer, citations = extract_citations("Plain answer.", [_chunk(1)])
     assert answer == "Plain answer."
     assert citations == []
+
+
+def test_extract_citations_includes_capped_normalized_text():
+    long_text = "word " * 600  # 3000 chars
+    answer, citations = extract_citations("Fixed [[1]] now.", [_chunk(1, text=long_text)])
+    assert [c["n"] for c in citations] == [1]
+    text = citations[0]["text"]
+    assert len(text) <= 1500
+    assert "  " not in text
+    assert text.startswith("word word")
+
+
+def test_extract_citations_text_empty_when_chunk_has_none():
+    chunk = _chunk(1)
+    chunk.pop("text")
+    _, citations = extract_citations("See [[1]].", [chunk])
+    assert citations[0]["text"] == ""
