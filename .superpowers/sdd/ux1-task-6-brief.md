### Task 6: Frontend â€” `AIStateBlock` + `QuotaNotice` primitives

**Files:**
- Create: `frontend/src/components/common/AIStateBlock.jsx`, `frontend/src/components/common/AIStateBlock.test.jsx`, `frontend/src/stories/AIStateBlock.stories.jsx`
- Create: `frontend/src/components/common/QuotaNotice.jsx`, `frontend/src/components/common/QuotaNotice.test.jsx`, `frontend/src/stories/QuotaNotice.stories.jsx`

**Interfaces:**
- Consumes: `Alert, Button, Spinner, Skeleton, EmptyState` from `components/ui/StyleComponents`.
- Produces (exact, used by Task 7+):
  - `<AIStateBlock variant="loading|empty|error|degraded|rate_limited|disabled" title? description? detail? onRetry? retryLabel? />` â€” `loading` has `role="status" aria-live="polite"`; `error` has `role="alert"` and renders retry `Button` when `onRetry` given; `degraded`/`disabled` are `Alert` variants warning/info; `rate_limited` renders a `QuotaNotice`.
  - `<QuotaNotice retryAfter={number|null} onRetry? />` â€” counts down whole seconds from `retryAfter` to 0, then offers `onRetry` button; `retryAfter=null` â†’ indeterminate copy. Announces via `role="status"`.

- [ ] **Step 1: Write failing tests** â€” create `frontend/src/components/common/AIStateBlock.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AIStateBlock } from "./AIStateBlock";

describe("AIStateBlock", () => {
  it("loading renders polite status region with title", () => {
    render(<AIStateBlock variant="loading" title="Analyzing scan data..." />);
    const region = screen.getByRole("status");
    expect(region).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Analyzing scan data...")).toBeInTheDocument();
  });

  it("error is an alert with working retry", async () => {
    const onRetry = vi.fn();
    render(<AIStateBlock variant="error" title="Connection lost" detail="stream ended" onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("stream ended")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("degraded and disabled map to titled alerts", () => {
    const { unmount } = render(<AIStateBlock variant="degraded" description="provider fell back" />);
    expect(screen.getByRole("status")).toBeTruthy();
    unmount();
    render(<AIStateBlock variant="disabled" description="feature off" />);
    expect(screen.getByText("feature off")).toBeInTheDocument();
  });

  it("empty uses EmptyState title", () => {
    render(<AIStateBlock variant="empty" title="No results" />);
    expect(screen.getByText("No results")).toBeInTheDocument();
  });
});
```

Create `frontend/src/components/common/QuotaNotice.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act, fireEvent } from "@testing-library/react";
import { QuotaNotice } from "./QuotaNotice";

describe("QuotaNotice", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("counts down from retryAfter then enables retry", () => {
    const onRetry = vi.fn();
    render(<QuotaNotice retryAfter={3} onRetry={onRetry} />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText(/retry in 3s/i)).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.getByText(/retry in 2s/i)).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(2000));
    expect(screen.getByRole("button", { name: /try again/i })).not.toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("indeterminate when retryAfter is null", () => {
    render(<QuotaNotice retryAfter={null} />);
    expect(screen.getByText(/rate limit reached/i)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/components/common/`
Expected: FAIL â€” both modules unresolvable.

- [ ] **Step 3: Implement** â€” create `frontend/src/components/common/AIStateBlock.jsx`:

```jsx
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import { Alert, Button, EmptyState, Skeleton, Spinner } from "../ui/StyleComponents";
import { QuotaNotice } from "./QuotaNotice";

export const AIStateBlock = ({
  variant = "loading",
  title,
  description,
  detail,
  onRetry,
  retryLabel = "Retry",
  quotaRetryAfter = null,
  onQuotaRetry,
  className = "",
}) => {
  if (variant === "loading") {
    return (
      <div className={`flex items-start gap-3 p-4 ${className}`} role="status" aria-live="polite">
        <Spinner size="sm" />
        <div className="flex-1 space-y-2">
          <p className="text-sm text-gray-400">{title || "Working..."}</p>
          <Skeleton variant="text" />
          <Skeleton variant="text" className="w-3/4" />
        </div>
      </div>
    );
  }

  if (variant === "empty") {
    return (
      <div className={className}>
        <EmptyState
          icon={<SparklesIcon className="w-10 h-10 text-gray-500" />}
          title={title || "Nothing here yet"}
          description={description}
        />
      </div>
    );
  }

  if (variant === "error") {
    return (
      <div role="alert" className={className}>
        <Alert variant="danger" title={title || "Something went wrong"}>
          {description}
          {detail && <span className="block mt-1 font-mono text-xs opacity-75">{detail}</span>}
          {onRetry && (
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={onRetry}
              leftIcon={<ArrowPathIcon className="w-4 h-4" />}
            >
              {retryLabel}
            </Button>
          )}
        </Alert>
      </div>
    );
  }

  if (variant === "degraded") {
    return (
      <div className={className} role="status" aria-live="polite">
        <Alert variant="warning" title={title || "Running in degraded mode"} icon={<ExclamationTriangleIcon className="w-5 h-5" />}>
          {description || "A fallback is handling this request; results may be limited."}
        </Alert>
      </div>
    );
  }

  if (variant === "disabled") {
    return (
      <div className={className} role="status" aria-live="polite">
        <Alert variant="info" title={title || "Feature disabled"} icon={<InformationCircleIcon className="w-5 h-5" />}>
          {description || "This feature is turned off by an administrator."}
        </Alert>
      </div>
    );
  }

  // rate_limited
  return (
    <div className={className}>
      <QuotaNotice retryAfter={quotaRetryAfter} onRetry={onQuotaRetry} />
    </div>
  );
};
```

Create `frontend/src/components/common/QuotaNotice.jsx`:

```jsx
import { useEffect, useState } from "react";
import { ClockIcon } from "@heroicons/react/24/outline";
import { Alert, Button } from "../ui/StyleComponents";

export const QuotaNotice = ({ retryAfter = null, onRetry }) => {
  const [secondsLeft, setSecondsLeft] = useState(retryAfter ?? null);

  useEffect(() => {
    setSecondsLeft(retryAfter ?? null);
    if (retryAfter == null) return undefined;
    const timer = setInterval(() => {
      setSecondsLeft((s) => (s == null ? null : Math.max(0, s - 1)));
    }, 1000);
    return () => clearInterval(timer);
  }, [retryAfter]);

  const ready = secondsLeft === 0;

  return (
    <div role="status" aria-live="polite">
      <Alert
        variant="warning"
        title="Rate limit reached"
        icon={<ClockIcon className="w-5 h-5" />}
      >
        {secondsLeft != null ? `AI requests are limited â€” retry in ${secondsLeft}s.` : "AI requests are limited right now. Try again shortly."}
        {onRetry && secondsLeft === 0 && (
          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        )}
      </Alert>
      {!ready && secondsLeft != null && <span className="sr-only">{secondsLeft}s remaining</span>}
    </div>
  );
};
```

Create `frontend/src/stories/AIStateBlock.stories.jsx`:

```jsx
import { AIStateBlock } from "../components/common/AIStateBlock";

export default {
  title: "AI/AIStateBlock",
  component: AIStateBlock,
  argTypes: {
    variant: {
      control: "select",
      options: ["loading", "empty", "error", "degraded", "rate_limited", "disabled"],
    },
    title: { control: "text" },
    description: { control: "text" },
    detail: { control: "text" },
  },
};

export const Loading = { args: { variant: "loading", title: "Analyzing scan data..." } };
export const Empty = { args: { variant: "empty", title: "No results" } };
export const ErrorWithRetry = {
  args: { variant: "error", title: "Connection lost", detail: "stream ended mid-answer", onRetry: () => {} },
};
export const Degraded = { args: { variant: "degraded", description: "Falling back to the smaller model." } };
export const Disabled = { args: { variant: "disabled", description: "Investigate agent is disabled." } };
export const RateLimited = { args: { variant: "rate_limited", quotaRetryAfter: 30 } };
```

Create `frontend/src/stories/QuotaNotice.stories.jsx`:

```jsx
import { QuotaNotice } from "../components/common/QuotaNotice";

export default {
  title: "AI/QuotaNotice",
  component: QuotaNotice,
  argTypes: {
    retryAfter: { control: "number" },
  },
};

export const WithCountdown = { args: { retryAfter: 30, onRetry: () => {} } };
export const Indeterminate = { args: { retryAfter: null } };
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npm test -- src/components/common/`
Expected: PASS (6 tests).

- [ ] **Step 5: Stories collect + lint**

Run: `npm run build` then `npm run lint`
Expected: both succeed (build proves story imports resolve; lint delta â‰¤ 0 vs baseline per Global Constraints).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/components/common/AIStateBlock.jsx frontend/src/components/common/AIStateBlock.test.jsx frontend/src/stories/AIStateBlock.stories.jsx frontend/src/components/common/QuotaNotice.jsx frontend/src/components/common/QuotaNotice.test.jsx frontend/src/stories/QuotaNotice.stories.jsx
git commit -m "feat: AIStateBlock + QuotaNotice primitives"
```

---

