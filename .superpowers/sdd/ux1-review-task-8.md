## Commits
e415608 feat: live citation chips + CWE side panel

## Diff stat
 frontend/src/components/reports/AIChatPanel.jsx    | 11 ++++
 frontend/src/components/reports/CitationChip.jsx   | 18 ++++++
 frontend/src/components/reports/CitationPanel.jsx  | 21 +++++++
 .../src/components/reports/CitationPanel.test.jsx  | 30 +++++++++
 frontend/src/components/reports/MessageContent.jsx | 71 ++++++++++++++++++----
 .../src/components/reports/MessageContent.test.jsx | 69 +++++++++++++++++++++
 frontend/src/stories/CitationChip.stories.jsx      | 24 ++++++++
 7 files changed, 233 insertions(+), 11 deletions(-)

## Full diff (U10)
diff --git a/frontend/src/components/reports/AIChatPanel.jsx b/frontend/src/components/reports/AIChatPanel.jsx
index 6aadc8e..925a171 100644
--- a/frontend/src/components/reports/AIChatPanel.jsx
+++ b/frontend/src/components/reports/AIChatPanel.jsx
@@ -7,20 +7,21 @@ import {
   LightBulbIcon,
   PaperAirplaneIcon,
   ShieldCheckIcon,
   SparklesIcon,
   XMarkIcon,
 } from "@heroicons/react/24/outline";
 import { Button, Input, Spinner } from "../ui/StyleComponents";
 import { AIStateBlock } from "../common/AIStateBlock";
 import { QuotaNotice } from "../common/QuotaNotice";
 import { MessageContent } from "./MessageContent";
+import { CitationPanel } from "./CitationPanel";
 import { useConversation } from "../../hooks/useConversation";
 import { useSSEStream } from "../../hooks/useSSEStream";
 
 const SUGGESTED_QUESTIONS = [
   "What are the most critical vulnerabilities in this scan?",
   "How can I fix the SQL injection vulnerabilities found?",
   "What's the overall security posture of this project?",
   "Which compliance frameworks are impacted?",
   "Show me the riskiest finding and how to remediate it.",
 ];
@@ -35,20 +36,21 @@ const getIconForText = (text) => {
     return <CodeBracketIcon className="w-4 h-4 text-cyan-400" />;
   if (lower.includes("compliance") || lower.includes("framework"))
     return <LightBulbIcon className="w-4 h-4 text-amber-400" />;
   return <SparklesIcon className="w-4 h-4 text-violet-400" />;
 };
 
 export const AIChatPanel = ({ scanId }) => {
   const [input, setInput] = useState("");
   const [streamError, setStreamError] = useState(null);
   const [rateLimit, setRateLimit] = useState(null); // number | null (null = inactive)
+  const [citation, setCitation] = useState(null); // {n, citation} | null
   const messagesEndRef = useRef(null);
   const {
     messages,
     pushUser,
     beginAssistant,
     appendDelta,
     finishAssistant,
     settleAssistant,
     failAssistant,
     removeMessage,
@@ -211,20 +213,22 @@ export const AIChatPanel = ({ scanId }) => {
                       <div className="flex items-center gap-1 mb-1">
                         <SparklesIcon className="w-3 h-3 text-violet-400" />
                         <span className="text-[10px] text-violet-400 uppercase tracking-wider font-medium">
                           {msg.model}
                         </span>
                       </div>
                     )}
                     <MessageContent
                       text={msg.streaming ? msg.text : (msg.content ?? msg.text)}
                       streaming={msg.streaming}
+                      citations={msg.citations}
+                      onCitationClick={(n, cite) => setCitation({ n, citation: cite })}
                     />
                     {msg.partial && !msg.streaming && !msg.isError && (
                       <p className="mt-1 text-[10px] text-amber-300/80">
                         Partial response ΓÇö connection ended early.
                       </p>
                     )}
                   </div>
                 )}
               </motion.div>
             )
@@ -290,13 +294,20 @@ export const AIChatPanel = ({ scanId }) => {
               size="md"
               gradient
               onClick={() => sendMessage()}
               disabled={!input.trim()}
               aria-label="Send message"
               leftIcon={<PaperAirplaneIcon className="w-5 h-5" />}
             />
           )}
         </div>
       </div>
+
+      <CitationPanel
+        isOpen={citation != null}
+        onClose={() => setCitation(null)}
+        n={citation?.n ?? 1}
+        citation={citation?.citation ?? null}
+      />
     </motion.div>
   );
 };
diff --git a/frontend/src/components/reports/CitationChip.jsx b/frontend/src/components/reports/CitationChip.jsx
new file mode 100644
index 0000000..9807243
--- /dev/null
+++ b/frontend/src/components/reports/CitationChip.jsx
@@ -0,0 +1,18 @@
+import { Badge } from "../ui/StyleComponents";
+
+export const CitationChip = ({ n, citation, pending = false, onClick }) => {
+  const label = pending ? `${n}ΓÇª` : citation?.header || citation?.source_id || `[${n}]`;
+  return (
+    <button
+      type="button"
+      disabled={pending}
+      onClick={onClick}
+      aria-label={pending ? `Citation ${n} loading` : `Citation ${n}: ${label}`}
+      className="mx-0.5 inline-block max-w-[12rem] align-baseline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900 rounded-full disabled:cursor-default"
+    >
+      <Badge variant="info" className="max-w-full truncate block">
+        {label}
+      </Badge>
+    </button>
+  );
+};
diff --git a/frontend/src/components/reports/CitationPanel.jsx b/frontend/src/components/reports/CitationPanel.jsx
new file mode 100644
index 0000000..edc4654
--- /dev/null
+++ b/frontend/src/components/reports/CitationPanel.jsx
@@ -0,0 +1,21 @@
+import { Badge, Modal } from "../ui/StyleComponents";
+
+export const CitationPanel = ({ isOpen, onClose, n, citation }) => (
+  <Modal
+    isOpen={isOpen}
+    onClose={onClose}
+    size="xl"
+    title={citation?.header ? `Citation [${n}] ΓÇö ${citation.header}` : `Citation [${n}]`}
+  >
+    <div className="space-y-4">
+      <div className="flex flex-wrap items-center gap-2">
+        {citation?.source_id && <Badge variant="info">{citation.source_id}</Badge>}
+        {citation?.cwe_id && <Badge variant="warning">{citation.cwe_id}</Badge>}
+        {citation?.source && <Badge>{citation.source}</Badge>}
+      </div>
+      <p className="text-sm text-gray-300 whitespace-pre-wrap">
+        {citation?.text || "No source text available."}
+      </p>
+    </div>
+  </Modal>
+);
diff --git a/frontend/src/components/reports/CitationPanel.test.jsx b/frontend/src/components/reports/CitationPanel.test.jsx
new file mode 100644
index 0000000..fbf2fb1
--- /dev/null
+++ b/frontend/src/components/reports/CitationPanel.test.jsx
@@ -0,0 +1,30 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen, fireEvent } from "@testing-library/react";
+import { CitationPanel } from "./CitationPanel";
+
+const CITATION = {
+  n: 1,
+  header: "CWE-89: SQL Injection",
+  source: "cwe",
+  source_id: "CWE-89",
+  cwe_id: "89",
+  text: "Use parameterized queries.",
+};
+
+describe("CitationPanel", () => {
+  it("renders citation body and closes via onClose", () => {
+    const onClose = vi.fn();
+    render(<CitationPanel isOpen onClose={onClose} n={1} citation={CITATION} />);
+    expect(screen.getByRole("dialog")).toBeTruthy();
+    expect(screen.getByText(/CWE-89: SQL Injection/)).toBeInTheDocument();
+    expect(screen.getByText("Use parameterized queries.")).toBeInTheDocument();
+    expect(screen.getByText("CWE-89")).toBeInTheDocument();
+    fireEvent.keyDown(document, { key: "Escape" });
+    expect(onClose).toHaveBeenCalled();
+  });
+
+  it("handles missing citation gracefully", () => {
+    render(<CitationPanel isOpen onClose={() => {}} n={3} citation={null} />);
+    expect(screen.getByText("No source text available.")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/reports/MessageContent.jsx b/frontend/src/components/reports/MessageContent.jsx
index beb4a02..cff9947 100644
--- a/frontend/src/components/reports/MessageContent.jsx
+++ b/frontend/src/components/reports/MessageContent.jsx
@@ -1,11 +1,60 @@
-export const MessageContent = ({ text, streaming = false }) => (
-  <p className="text-sm whitespace-pre-wrap break-words">
-    {text}
-    {streaming && (
-      <span
-        className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
-        aria-hidden="true"
-      />
-    )}
-  </p>
-);
+import { CitationChip } from "./CitationChip";
+
+// eslint-disable-next-line react-refresh/only-export-components
+export function parseSegments(text, citations) {
+  if (!text) return [];
+  const segments = [];
+  if (!citations || citations.length === 0) {
+    const re = /\[\[(\d+)\]\]/g;
+    let last = 0;
+    let match;
+    while ((match = re.exec(text)) !== null) {
+      if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
+      segments.push({ type: "chip", n: parseInt(match[1], 10), citation: null, pending: true });
+      last = match.index + match[0].length;
+    }
+    if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
+    return segments;
+  }
+  const byN = new Map(citations.map((c) => [c.n, c]));
+  const re = /\[(\d+)\]/g;
+  let last = 0;
+  let match;
+  while ((match = re.exec(text)) !== null) {
+    const n = parseInt(match[1], 10);
+    const citation = byN.get(n);
+    if (!citation) continue; // unknown [n] stays inside the next text slice
+    if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
+    segments.push({ type: "chip", n, citation, pending: false });
+    last = match.index + match[0].length;
+  }
+  if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
+  return segments;
+}
+
+export const MessageContent = ({ text, citations = null, streaming = false, onCitationClick }) => {
+  const segments = parseSegments(text, citations);
+  return (
+    <p className="text-sm whitespace-pre-wrap break-words">
+      {segments.map((seg, i) =>
+        seg.type === "text" ? (
+          <span key={i}>{seg.value}</span>
+        ) : (
+          <CitationChip
+            key={i}
+            n={seg.n}
+            citation={seg.citation}
+            pending={seg.pending}
+            onClick={() => onCitationClick?.(seg.n, seg.citation)}
+          />
+        )
+      )}
+      {streaming && (
+        <span
+          className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
+          aria-hidden="true"
+        />
+      )}
+    </p>
+  );
+};
diff --git a/frontend/src/components/reports/MessageContent.test.jsx b/frontend/src/components/reports/MessageContent.test.jsx
new file mode 100644
index 0000000..0ac7493
--- /dev/null
+++ b/frontend/src/components/reports/MessageContent.test.jsx
@@ -0,0 +1,69 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen, fireEvent } from "@testing-library/react";
+import { MessageContent, parseSegments } from "./MessageContent";
+
+const CITATIONS = [
+  {
+    n: 1,
+    header: "CWE-89: SQL Injection",
+    source: "cwe",
+    source_id: "CWE-89",
+    cwe_id: "89",
+    text: "Use parameterized queries.",
+  },
+  {
+    n: 2,
+    header: "Remediation guidance",
+    source: "guidance",
+    source_id: "G-2",
+    cwe_id: null,
+    text: "Escape output.",
+  },
+];
+
+describe("parseSegments", () => {
+  it("turns streaming [[n]] markers into pending chips", () => {
+    const segments = parseSegments("See [[2]] now.", null);
+    expect(segments).toEqual([
+      { type: "text", value: "See " },
+      { type: "chip", n: 2, citation: null, pending: true },
+      { type: "text", value: " now." },
+    ]);
+  });
+
+  it("hydrates final [n] markers against citations", () => {
+    const segments = parseSegments("See [1] and [2].", CITATIONS);
+    expect(segments.filter((s) => s.type === "chip").map((s) => s.citation.header)).toEqual([
+      "CWE-89: SQL Injection",
+      "Remediation guidance",
+    ]);
+  });
+
+  it("leaves unknown [n] as plain text", () => {
+    const segments = parseSegments("See [9].", CITATIONS);
+    expect(segments.every((s) => s.type === "text")).toBe(true);
+    expect(segments.map((s) => s.value).join("")).toBe("See [9].");
+  });
+});
+
+describe("MessageContent", () => {
+  it("renders hydrated chips as buttons and streams pending chips", () => {
+    render(<MessageContent text="See [[1]]." streaming citations={null} />);
+    const chip = screen.getByRole("button", { name: /citation 1/i });
+    expect(chip).toBeDisabled();
+
+    const onClick = vi.fn();
+    const { unmount } = render(
+      <MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />
+    );
+    unmount();
+    render(<MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />);
+    fireEvent.click(screen.getByRole("button", { name: /CWE-89/i }));
+    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
+  });
+
+  it("shows caret while streaming", () => {
+    const { container } = render(<MessageContent text="abc" streaming />);
+    expect(container.querySelector('[aria-hidden="true"].animate-pulse')).toBeTruthy();
+  });
+});
diff --git a/frontend/src/stories/CitationChip.stories.jsx b/frontend/src/stories/CitationChip.stories.jsx
new file mode 100644
index 0000000..f61adce
--- /dev/null
+++ b/frontend/src/stories/CitationChip.stories.jsx
@@ -0,0 +1,24 @@
+import { CitationChip } from "../components/reports/CitationChip";
+
+export default {
+  title: "AI/CitationChip",
+  component: CitationChip,
+  argTypes: {
+    pending: { control: "boolean" },
+  },
+};
+
+const CITATION = {
+  n: 1,
+  header: "CWE-89: SQL Injection",
+  source: "cwe",
+  source_id: "CWE-89",
+  cwe_id: "89",
+  text: "Use parameterized queries.",
+};
+
+export const Hydrated = { args: { n: 1, citation: CITATION, onClick: () => {} } };
+export const Pending = { args: { n: 2, citation: null, pending: true } };
+export const NoHeader = {
+  args: { n: 3, citation: { ...CITATION, header: null }, onClick: () => {} },
+};
