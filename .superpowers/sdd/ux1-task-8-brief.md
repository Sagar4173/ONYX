### Task 8: Frontend â€” live citation chips + CWE side panel

**Files:**
- Modify: `frontend/src/components/reports/MessageContent.jsx` (upgrade to segments + chips)
- Create: `frontend/src/components/reports/CitationChip.jsx`, `frontend/src/components/reports/CitationPanel.jsx`
- Test: `frontend/src/components/reports/MessageContent.test.jsx`
- Create story: `frontend/src/stories/CitationChip.stories.jsx`

**Interfaces:**
- Consumes: `Badge`, `Modal` primitives; `MessageContent` from Task 7; citation dict `{n, header, source, source_id, cwe_id, text}` (Task 1).
- Produces: `parseSegments(text, citations) -> [{type:"text",value} | {type:"chip",n,citation,pending}]`; `<CitationChip n citation pending onClick>`; `<CitationPanel isOpen onClose n citation>` (Modal size `xl`, focus restore handled by Modal). Panel state lives in `AIChatPanel`.

- [ ] **Step 1: Write failing tests** â€” create `frontend/src/components/reports/MessageContent.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MessageContent, parseSegments } from "./MessageContent";

const CITATIONS = [
  { n: 1, header: "CWE-89: SQL Injection", source: "cwe", source_id: "CWE-89", cwe_id: "89", text: "Use parameterized queries." },
  { n: 2, header: "Remediation guidance", source: "guidance", source_id: "G-2", cwe_id: null, text: "Escape output." },
];

describe("parseSegments", () => {
  it("turns streaming [[n]] markers into pending chips", () => {
    const segments = parseSegments("See [[2]] now.", null);
    expect(segments).toEqual([
      { type: "text", value: "See " },
      { type: "chip", n: 2, citation: null, pending: true },
      { type: "text", value: " now." },
    ]);
  });

  it("hydrates final [n] markers against citations", () => {
    const segments = parseSegments("See [1] and [2].", CITATIONS);
    expect(segments.filter((s) => s.type === "chip").map((s) => s.citation.header)).toEqual([
      "CWE-89: SQL Injection",
      "Remediation guidance",
    ]);
  });

  it("leaves unknown [n] as plain text", () => {
    const segments = parseSegments("See [9].", CITATIONS);
    expect(segments.every((s) => s.type === "text")).toBe(true);
    expect(segments.map((s) => s.value).join("")).toBe("See [9].");
  });
});

describe("MessageContent", () => {
  it("renders hydrated chips as buttons and streams pending chips", () => {
    render(<MessageContent text="See [[1]]." streaming citations={null} />);
    const chip = screen.getByRole("button", { name: /citation 1/i });
    expect(chip).toBeDisabled();

    const onClick = vi.fn();
    const { unmount } = render(
      <MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />
    );
    unmount();
    render(<MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />);
    fireEvent.click(screen.getByRole("button", { name: /CWE-89/i }));
    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
  });

  it("shows caret while streaming", () => {
    const { container } = render(<MessageContent text="abc" streaming />);
    expect(container.querySelector('[aria-hidden="true"].animate-pulse')).toBeTruthy();
  });
});
```

Create `frontend/src/components/reports/CitationPanel.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { CitationPanel } from "./CitationPanel";

const CITATION = { n: 1, header: "CWE-89: SQL Injection", source: "cwe", source_id: "CWE-89", cwe_id: "89", text: "Use parameterized queries." };

describe("CitationPanel", () => {
  it("renders citation body and closes via onClose", () => {
    const onClose = vi.fn();
    render(<CitationPanel isOpen onClose={onClose} n={1} citation={CITATION} />);
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByText(/CWE-89: SQL Injection/)).toBeInTheDocument();
    expect(screen.getByText("Use parameterized queries.")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("handles missing citation gracefully", () => {
    render(<CitationPanel isOpen onClose={() => {}} n={3} citation={null} />);
    expect(screen.getByText("No source text available.")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/components/reports/MessageContent.test.jsx src/components/reports/CitationPanel.test.jsx`
Expected: FAIL â€” `parseSegments` not exported; `CitationPanel` unresolvable.

- [ ] **Step 3: Implement `CitationChip`** â€” create `frontend/src/components/reports/CitationChip.jsx`:

```jsx
import { Badge } from "../ui/StyleComponents";

export const CitationChip = ({ n, citation, pending = false, onClick }) => {
  const label = pending ? `${n}â€¦` : citation?.header || citation?.source_id || `[${n}]`;
  return (
    <button
      type="button"
      disabled={pending}
      onClick={onClick}
      aria-label={pending ? `Citation ${n} loading` : `Citation ${n}: ${label}`}
      className="mx-0.5 inline-block max-w-[12rem] align-baseline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900 rounded-full disabled:cursor-default"
    >
      <Badge variant="info" className="max-w-full truncate block">
        {label}
      </Badge>
    </button>
  );
};
```

- [ ] **Step 4: Implement `CitationPanel`** â€” create `frontend/src/components/reports/CitationPanel.jsx`:

```jsx
import { Badge, Modal } from "../ui/StyleComponents";

export const CitationPanel = ({ isOpen, onClose, n, citation }) => (
  <Modal
    isOpen={isOpen}
    onClose={onClose}
    size="xl"
    title={citation?.header ? `Citation [${n}] â€” ${citation.header}` : `Citation [${n}]`}
  >
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {citation?.source_id && <Badge variant="info">{citation.source_id}</Badge>}
        {citation?.cwe_id && <Badge variant="warning">{citation.cwe_id}</Badge>}
        {citation?.source && <Badge>{citation.source}</Badge>}
      </div>
      <p className="text-sm text-gray-300 whitespace-pre-wrap">
        {citation?.text || "No source text available."}
      </p>
    </div>
  </Modal>
);
```

- [ ] **Step 5: Upgrade `MessageContent`** â€” replace `frontend/src/components/reports/MessageContent.jsx` with:

```jsx
import { CitationChip } from "./CitationChip";

export function parseSegments(text, citations) {
  if (!text) return [];
  const segments = [];
  if (!citations || citations.length === 0) {
    const re = /\[\[(\d+)\]\]/g;
    let last = 0;
    let match;
    while ((match = re.exec(text)) !== null) {
      if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
      segments.push({ type: "chip", n: parseInt(match[1], 10), citation: null, pending: true });
      last = match.index + match[0].length;
    }
    if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
    return segments;
  }
  const byN = new Map(citations.map((c) => [c.n, c]));
  const re = /\[(\d+)\]/g;
  let last = 0;
  let match;
  while ((match = re.exec(text)) !== null) {
    const n = parseInt(match[1], 10);
    const citation = byN.get(n);
    if (!citation) continue; // unknown [n] stays inside the next text slice
    if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
    segments.push({ type: "chip", n, citation, pending: false });
    last = match.index + match[0].length;
  }
  if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
  return segments;
}

export const MessageContent = ({ text, citations = null, streaming = false, onCitationClick }) => {
  const segments = parseSegments(text, citations);
  return (
    <p className="text-sm whitespace-pre-wrap break-words">
      {segments.map((seg, i) =>
        seg.type === "text" ? (
          <span key={i}>{seg.value}</span>
        ) : (
          <CitationChip
            key={i}
            n={seg.n}
            citation={seg.citation}
            pending={seg.pending}
            onClick={() => onCitationClick?.(seg.n, seg.citation)}
          />
        )
      )}
      {streaming && (
        <span
          className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
          aria-hidden="true"
        />
      )}
    </p>
  );
};
```

- [ ] **Step 6: Wire the panel into `AIChatPanel`** â€” three edits to `frontend/src/components/reports/AIChatPanel.jsx`:

1. Add imports after `MessageContent`:
```jsx
import { CitationPanel } from "./CitationPanel";
```
2. Add state after `const [rateLimit, setRateLimit] = useState(null);`:
```jsx
  const [citation, setCitation] = useState(null); // {n, citation} | null
```
3. Pass handler + citation into the assistant bubble's `MessageContent` (replace that JSX block):
```jsx
                    <MessageContent
                      text={msg.streaming ? msg.text : msg.content ?? msg.text}
                      streaming={msg.streaming}
                      citations={msg.citations}
                      onCitationClick={(n, cite) => setCitation({ n, citation: cite })}
                    />
```
4. Render the panel just before the closing `</motion.div>` of the component root (after the input row's `</div>` blocks):
```jsx
      <CitationPanel
        isOpen={citation != null}
        onClose={() => setCitation(null)}
        n={citation?.n ?? 1}
        citation={citation?.citation ?? null}
      />
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `npm test -- src/components/reports/`
Expected: PASS â€” MessageContent (4) + CitationPanel (2) + AIChatPanel (4) + any others in the folder.

- [ ] **Step 8: Story + gates + commit**

Create `frontend/src/stories/CitationChip.stories.jsx`:

```jsx
import { CitationChip } from "../components/reports/CitationChip";

export default {
  title: "AI/CitationChip",
  component: CitationChip,
  argTypes: {
    pending: { control: "boolean" },
  },
};

const CITATION = {
  n: 1,
  header: "CWE-89: SQL Injection",
  source: "cwe",
  source_id: "CWE-89",
  cwe_id: "89",
  text: "Use parameterized queries.",
};

export const Hydrated = { args: { n: 1, citation: CITATION, onClick: () => {} } };
export const Pending = { args: { n: 2, citation: null, pending: true } };
export const NoHeader = { args: { n: 3, citation: { ...CITATION, header: null }, onClick: () => {} } };
```

Run: `npm test` (all) then `npm run lint` then `npm run build`
Expected: all green; lint delta â‰¤ 0 vs baseline; build succeeds.

```powershell
git add frontend/src/components/reports/MessageContent.jsx frontend/src/components/reports/CitationChip.jsx frontend/src/components/reports/CitationPanel.jsx frontend/src/components/reports/MessageContent.test.jsx frontend/src/components/reports/CitationPanel.test.jsx frontend/src/components/reports/AIChatPanel.jsx frontend/src/stories/CitationChip.stories.jsx
git commit -m "feat: live citation chips + CWE side panel"
```

---

