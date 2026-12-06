### Task 6: Frontend — `useTriageShortcuts` + `ShortcutOverlay` + hint strip

**Files:**
- Create: `frontend/src/hooks/useTriageShortcuts.js` · `frontend/src/hooks/useTriageShortcuts.test.jsx` · `frontend/src/components/triage/ShortcutOverlay.jsx` · `frontend/src/components/triage/ShortcutOverlay.test.jsx`

**Interfaces:**
- Consumes: `Modal` from `ui/StyleComponents` (Esc → `onClose` handled inside Modal at `StyleComponents.jsx:422`; focus-in + trap fixed in plan 1).
- Produces:
  - `useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp })` — one `document` keydown listener: ignores modified keys (`meta/ctrl/alt` — `shift` allowed for `?`), ignores `input`/`textarea`/`select`/contentEditable targets; maps `a/f/d/u` → `onLabel("accepted"/"false_positive"/"dismissed"/"untriaged")`, `j`→`onMove(1)`, `k`→`onMove(-1)`, `?`→`onToggleHelp()`; each matching key `preventDefault()`s. Handlers may be recreated per render (effect re-registers).
  - `ShortcutOverlay({ isOpen, onClose })` — `Modal size="sm"` titled "Triage shortcuts" listing J/K, A, F, D, U, ?, Esc rows.
  - `KeyboardHintStrip()` — footer text: `J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts`.
- Safety note: only one surface mounts per tab (`ReportDetails` unmounts inactive tabs), so never two listeners at once.

- [ ] **Step 1: Write the failing tests** — create `frontend/src/hooks/useTriageShortcuts.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, fireEvent } from "@testing-library/react";
import { useTriageShortcuts } from "./useTriageShortcuts";

function setup(enabled = true) {
  const onLabel = vi.fn();
  const onMove = vi.fn();
  const onToggleHelp = vi.fn();
  renderHook(() => useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp }));
  return { onLabel, onMove, onToggleHelp };
}

beforeEach(() => vi.clearAllMocks());

describe("useTriageShortcuts", () => {
  it("maps label and movement keys", () => {
    const { onLabel, onMove } = setup();
    fireEvent.keyDown(document, { key: "a" });
    fireEvent.keyDown(document, { key: "F" });
    fireEvent.keyDown(document, { key: "d" });
    fireEvent.keyDown(document, { key: "u" });
    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "K" });
    expect(onLabel.mock.calls).toEqual([
      ["accepted"],
      ["false_positive"],
      ["dismissed"],
      ["untriaged"],
    ]);
    expect(onMove.mock.calls).toEqual([[1], [-1]]);
  });

  it("opens help on ?", () => {
    const { onToggleHelp } = setup();
    fireEvent.keyDown(document, { key: "?" });
    expect(onToggleHelp).toHaveBeenCalledTimes(1);
  });

  it("suppresses keys while typing and with modifiers", () => {
    const { onLabel, onMove } = setup();
    const input = document.createElement("input");
    document.body.appendChild(input);
    fireEvent.keyDown(input, { key: "a" });
    fireEvent.keyDown(document, { key: "j", ctrlKey: true });
    fireEvent.keyDown(document, { key: "j", metaKey: true });
    expect(onLabel).not.toHaveBeenCalled();
    expect(onMove).not.toHaveBeenCalled();
  });

  it("does nothing when disabled", () => {
    const { onLabel, onMove, onToggleHelp } = setup(false);
    fireEvent.keyDown(document, { key: "a" });
    fireEvent.keyDown(document, { key: "?" });
    expect(onLabel).not.toHaveBeenCalled();
    expect(onMove).not.toHaveBeenCalled();
    expect(onToggleHelp).not.toHaveBeenCalled();
  });
});
```

Create `frontend/src/components/triage/ShortcutOverlay.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ShortcutOverlay, KeyboardHintStrip } from "./ShortcutOverlay";

describe("ShortcutOverlay", () => {
  it("lists the triage keys in a dialog and closes on Escape", () => {
    const onClose = vi.fn();
    render(<ShortcutOverlay isOpen onClose={onClose} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
    expect(screen.getByText("Next / previous finding")).toBeInTheDocument();
    expect(screen.getByText("Accept (mark true positive)")).toBeInTheDocument();
    expect(screen.getByText("Untriage (clear your label)")).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("renders nothing when closed", () => {
    render(<ShortcutOverlay isOpen={false} onClose={vi.fn()} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("KeyboardHintStrip", () => {
  it("shows the discoverable hint line", () => {
    render(<KeyboardHintStrip />);
    expect(
      screen.getByText(
        /J\/K move · A accept · F false positive · D dismiss · U untriage · \? shortcuts/
      )
    ).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx`
Expected: FAIL — both modules do not exist.

- [ ] **Step 3: Implement `frontend/src/hooks/useTriageShortcuts.js`**

```js
import { useEffect } from "react";

const LABEL_KEYS = {
  a: "accepted",
  f: "false_positive",
  d: "dismissed",
  u: "untriaged",
};

export function useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp }) {
  useEffect(() => {
    if (!enabled) return undefined;

    const handler = (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }

      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;

      if (key === "?") {
        event.preventDefault();
        onToggleHelp?.();
        return;
      }
      if (LABEL_KEYS[key]) {
        event.preventDefault();
        onLabel?.(LABEL_KEYS[key]);
        return;
      }
      if (key === "j") {
        event.preventDefault();
        onMove?.(1);
        return;
      }
      if (key === "k") {
        event.preventDefault();
        onMove?.(-1);
      }
    };

    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [enabled, onLabel, onMove, onToggleHelp]);
}
```

- [ ] **Step 4: Implement `frontend/src/components/triage/ShortcutOverlay.jsx`**

```jsx
import { Modal } from "../ui/StyleComponents";

const SHORTCUT_ROWS = [
  ["J / K", "Next / previous finding"],
  ["A", "Accept (mark true positive)"],
  ["F", "False positive"],
  ["D", "Dismissed"],
  ["U", "Untriage (clear your label)"],
  ["?", "Show / hide this overlay"],
  ["Esc", "Close"],
];

export function ShortcutOverlay({ isOpen, onClose }) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Triage shortcuts" size="sm">
      <dl className="space-y-2">
        {SHORTCUT_ROWS.map(([keys, description]) => (
          <div key={keys} className="flex items-center justify-between gap-4 text-sm">
            <dt>
              <kbd className="px-2 py-0.5 bg-gray-700/60 border border-gray-600 rounded text-xs font-mono text-gray-200">
                {keys}
              </kbd>
            </dt>
            <dd className="text-gray-300 text-right">{description}</dd>
          </div>
        ))}
      </dl>
    </Modal>
  );
}

export function KeyboardHintStrip() {
  return (
    <p className="text-[11px] text-gray-500 text-center pt-2">
      J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts
    </p>
  );
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx`
Expected: PASS (4 + 3 tests).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/hooks/useTriageShortcuts.js frontend/src/hooks/useTriageShortcuts.test.jsx frontend/src/components/triage/ShortcutOverlay.jsx frontend/src/components/triage/ShortcutOverlay.test.jsx
git commit -m "feat: triage keyboard shortcuts overlay and hint strip"
```

---
