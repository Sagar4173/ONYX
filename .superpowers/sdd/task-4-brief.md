### Task 4: Frontend — `LabelControls` primitive (+ story)

**Files:**
- Create: `frontend/src/components/triage/LabelControls.jsx` · `frontend/src/components/triage/LabelControls.test.jsx` · `frontend/src/stories/LabelControls.stories.jsx`

**Interfaces:**
- Consumes: `LABEL_OPTIONS`, `UNTRIAGE_VALUE`, `displayLabel` from `../../utils/labels`; `Badge` from `../ui/StyleComponents`.
- Produces: `LabelControls({ value = null, onChange(label), compact = false, disabled = false })` — `role="group"` "Triage label"; three toggle buttons (Accept / False positive / Dismissed) with `aria-pressed` and accessible names (`Label as X` idle, `Your label: X` active); clicking the active button emits `untriaged`; full mode adds an explicit **Untriage** button when `value` set plus `Badge` **"Your label: \<past\>"**; compact mode = icon-only buttons (aria-label + title carry the name). Consumers pass `disabled={isPending}`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/triage/LabelControls.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LabelControls } from "./LabelControls";

describe("LabelControls", () => {
  it("renders the three label actions and reports selection", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls onChange={onChange} />);

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).toHaveBeenCalledWith("accepted");
    await user.click(screen.getByRole("button", { name: "Label as False positive" }));
    expect(onChange).toHaveBeenCalledWith("false_positive");
    await user.click(screen.getByRole("button", { name: "Label as Dismissed" }));
    expect(onChange).toHaveBeenCalledWith("dismissed");
  });

  it("shows current label, offers Untriage, and toggles via the active button", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls value="accepted" onChange={onChange} />);

    expect(screen.getByRole("button", { name: "Your label: Accepted" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByText("Your label: Accepted")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Untriage" }));
    expect(onChange).toHaveBeenCalledWith("untriaged");

    await user.click(screen.getByRole("button", { name: "Your label: Accepted" }));
    expect(onChange).toHaveBeenLastCalledWith("untriaged");
  });

  it("renders a compact icon row with accessible names", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls compact value="dismissed" onChange={onChange} />);

    const active = screen.getByRole("button", { name: "Your label: Dismissed" });
    expect(active).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("button", { name: "Untriage" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).toHaveBeenCalledWith("accepted");
  });

  it("ignores interaction while disabled", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls disabled onChange={onChange} />);
    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).not.toHaveBeenCalled();
  });
});
```

Note: in full (non-compact) mode with a value, the `Badge` text "Your label: Accepted" and the button's `aria-label` share the same string — query the badge via `screen.getByText("Your label: Accepted")` only if `getAllByText` shows two matches (aria-labels are not `getByText` matches, so no collision).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/triage/`
Expected: FAIL — module `LabelControls` does not exist.

- [ ] **Step 3: Implement `frontend/src/components/triage/LabelControls.jsx`**

```jsx
import {
  ArrowUturnLeftIcon,
  CheckCircleIcon,
  MinusCircleIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import { Badge } from "../ui/StyleComponents";
import { LABEL_OPTIONS, UNTRIAGE_VALUE, displayLabel } from "../../utils/labels";

const OPTION_ICONS = {
  accepted: CheckCircleIcon,
  false_positive: XCircleIcon,
  dismissed: MinusCircleIcon,
};

const ACTIVE_CLASSES = {
  accepted: "bg-emerald-500/20 text-emerald-300 border-emerald-500/50",
  false_positive: "bg-rose-500/20 text-rose-300 border-rose-500/50",
  dismissed: "bg-gray-500/25 text-gray-200 border-gray-500/50",
};

const IDLE_CLASSES =
  "bg-gray-800/60 text-gray-300 border-gray-600/60 hover:border-gray-500 hover:text-white";

export function LabelControls({ value = null, onChange, compact = false, disabled = false }) {
  const handle = (optionValue) => {
    if (disabled) return;
    onChange?.(optionValue === value ? UNTRIAGE_VALUE : optionValue);
  };

  return (
    <div role="group" aria-label="Triage label" className="flex flex-wrap items-center gap-2">
      {LABEL_OPTIONS.map((option) => {
        const Icon = OPTION_ICONS[option.value];
        const isActive = value === option.value;
        const a11y = isActive ? `Your label: ${option.past}` : `Label as ${option.label}`;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isActive}
            aria-label={a11y}
            title={a11y}
            disabled={disabled}
            onClick={() => handle(option.value)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg border font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 disabled:opacity-50 ${
              compact ? "h-7 w-7" : "px-3 py-1.5 text-sm"
            } ${isActive ? ACTIVE_CLASSES[option.value] : IDLE_CLASSES}`}
          >
            <Icon className="h-4 w-4" />
            {!compact && option.label}
          </button>
        );
      })}

      {value && !compact && (
        <button
          type="button"
          disabled={disabled}
          onClick={() => onChange?.(UNTRIAGE_VALUE)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 disabled:opacity-50"
        >
          <ArrowUturnLeftIcon className="h-4 w-4" />
          Untriage
        </button>
      )}

      {value && !compact && <Badge variant="info">Your label: {displayLabel(value)}</Badge>}
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cmd /c npm test -- src/components/triage/`
Expected: PASS (4 tests).

- [ ] **Step 5: Story + commit**

Create `frontend/src/stories/LabelControls.stories.jsx`:

```jsx
import { useState } from "react";
import { LabelControls } from "../components/triage/LabelControls";

export default {
  title: "Triage/LabelControls",
  component: LabelControls,
};

function Stateful(args) {
  const [value, setValue] = useState(args.value ?? null);
  return <LabelControls {...args} value={value} onChange={setValue} />;
}

export const FullUntriaged = { render: Stateful, args: { value: null } };
export const FullAccepted = { render: Stateful, args: { value: "accepted" } };
export const FullFalsePositive = { render: Stateful, args: { value: "false_positive" } };
export const Compact = { render: Stateful, args: { compact: true, value: "dismissed" } };
export const Disabled = { render: Stateful, args: { value: "accepted", disabled: true } };
```

Run: `cmd /c npm test -- src/components/triage/`
Expected: PASS.

```powershell
git add frontend/src/components/triage/LabelControls.jsx frontend/src/components/triage/LabelControls.test.jsx frontend/src/stories/LabelControls.stories.jsx
git commit -m "feat: LabelControls triage primitive"
```

---
