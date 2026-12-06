## Commits
ae56fb8 feat: AIStateBlock + QuotaNotice primitives

## Diff stat
 frontend/src/components/common/AIStateBlock.jsx    | 102 +++++++++++++++++++++
 .../src/components/common/AIStateBlock.test.jsx    |  44 +++++++++
 frontend/src/components/common/QuotaNotice.jsx     |  34 +++++++
 .../src/components/common/QuotaNotice.test.jsx     |  27 ++++++
 frontend/src/stories/AIStateBlock.stories.jsx      |  33 +++++++
 frontend/src/stories/QuotaNotice.stories.jsx       |  12 +++
 6 files changed, 252 insertions(+)

## Full diff (U10)
diff --git a/frontend/src/components/common/AIStateBlock.jsx b/frontend/src/components/common/AIStateBlock.jsx
new file mode 100644
index 0000000..0de6cfc
--- /dev/null
+++ b/frontend/src/components/common/AIStateBlock.jsx
@@ -0,0 +1,102 @@
+import {
+  ArrowPathIcon,
+  ExclamationTriangleIcon,
+  InformationCircleIcon,
+  SparklesIcon,
+} from "@heroicons/react/24/outline";
+import { Alert, Button, EmptyState, Skeleton, Spinner } from "../ui/StyleComponents";
+import { QuotaNotice } from "./QuotaNotice";
+
+export const AIStateBlock = ({
+  variant = "loading",
+  title,
+  description,
+  detail,
+  onRetry,
+  retryLabel = "Retry",
+  quotaRetryAfter = null,
+  onQuotaRetry,
+  className = "",
+}) => {
+  if (variant === "loading") {
+    return (
+      <div className={`flex items-start gap-3 p-4 ${className}`} role="status" aria-live="polite">
+        <Spinner size="sm" />
+        <div className="flex-1 space-y-2">
+          <p className="text-sm text-gray-400">{title || "Working..."}</p>
+          <Skeleton variant="text" />
+          <Skeleton variant="text" className="w-3/4" />
+        </div>
+      </div>
+    );
+  }
+
+  if (variant === "empty") {
+    return (
+      <div className={className}>
+        <EmptyState
+          icon={<SparklesIcon className="w-10 h-10 text-gray-500" />}
+          title={title || "Nothing here yet"}
+          description={description}
+        />
+      </div>
+    );
+  }
+
+  if (variant === "error") {
+    return (
+      <div role="alert" className={className}>
+        <Alert variant="danger" title={title || "Something went wrong"}>
+          {description}
+          {detail && <span className="block mt-1 font-mono text-xs opacity-75">{detail}</span>}
+          {onRetry && (
+            <Button
+              variant="outline"
+              size="sm"
+              className="mt-3"
+              onClick={onRetry}
+              leftIcon={<ArrowPathIcon className="w-4 h-4" />}
+            >
+              {retryLabel}
+            </Button>
+          )}
+        </Alert>
+      </div>
+    );
+  }
+
+  if (variant === "degraded") {
+    return (
+      <div className={className} role="status" aria-live="polite">
+        <Alert
+          variant="warning"
+          title={title || "Running in degraded mode"}
+          icon={<ExclamationTriangleIcon className="w-5 h-5" />}
+        >
+          {description || "A fallback is handling this request; results may be limited."}
+        </Alert>
+      </div>
+    );
+  }
+
+  if (variant === "disabled") {
+    return (
+      <div className={className} role="status" aria-live="polite">
+        <Alert
+          variant="info"
+          title={title || "Feature disabled"}
+          icon={<InformationCircleIcon className="w-5 h-5" />}
+        >
+          {description || "This feature is turned off by an administrator."}
+        </Alert>
+      </div>
+    );
+  }
+
+  // rate_limited
+  return (
+    <div className={className}>
+      <QuotaNotice retryAfter={quotaRetryAfter} onRetry={onQuotaRetry} />
+    </div>
+  );
+};
diff --git a/frontend/src/components/common/AIStateBlock.test.jsx b/frontend/src/components/common/AIStateBlock.test.jsx
new file mode 100644
index 0000000..c99bcd3
--- /dev/null
+++ b/frontend/src/components/common/AIStateBlock.test.jsx
@@ -0,0 +1,44 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen } from "@testing-library/react";
+import userEvent from "@testing-library/user-event";
+import { AIStateBlock } from "./AIStateBlock";
+
+describe("AIStateBlock", () => {
+  it("loading renders polite status region with title", () => {
+    render(<AIStateBlock variant="loading" title="Analyzing scan data..." />);
+    const region = screen.getByRole("status");
+    expect(region).toHaveAttribute("aria-live", "polite");
+    expect(screen.getByText("Analyzing scan data...")).toBeInTheDocument();
+  });
+
+  it("error is an alert with working retry", async () => {
+    const onRetry = vi.fn();
+    render(
+      <AIStateBlock
+        variant="error"
+        title="Connection lost"
+        detail="stream ended"
+        onRetry={onRetry}
+      />
+    );
+    expect(screen.getByRole("alert")).toBeInTheDocument();
+    expect(screen.getByText("stream ended")).toBeInTheDocument();
+    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
+    expect(onRetry).toHaveBeenCalledTimes(1);
+  });
+
+  it("degraded and disabled map to titled alerts", () => {
+    const { unmount } = render(
+      <AIStateBlock variant="degraded" description="provider fell back" />
+    );
+    expect(screen.getByRole("status")).toBeTruthy();
+    unmount();
+    render(<AIStateBlock variant="disabled" description="feature off" />);
+    expect(screen.getByText("feature off")).toBeInTheDocument();
+  });
+
+  it("empty uses EmptyState title", () => {
+    render(<AIStateBlock variant="empty" title="No results" />);
+    expect(screen.getByText("No results")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/common/QuotaNotice.jsx b/frontend/src/components/common/QuotaNotice.jsx
new file mode 100644
index 0000000..d65791d
--- /dev/null
+++ b/frontend/src/components/common/QuotaNotice.jsx
@@ -0,0 +1,34 @@
+import { useEffect, useState } from "react";
+import { ClockIcon } from "@heroicons/react/24/outline";
+import { Alert, Button } from "../ui/StyleComponents";
+
+export const QuotaNotice = ({ retryAfter = null, onRetry }) => {
+  const [secondsLeft, setSecondsLeft] = useState(retryAfter ?? null);
+
+  useEffect(() => {
+    setSecondsLeft(retryAfter ?? null);
+    if (retryAfter == null) return undefined;
+    const timer = setInterval(() => {
+      setSecondsLeft((s) => (s == null ? null : Math.max(0, s - 1)));
+    }, 1000);
+    return () => clearInterval(timer);
+  }, [retryAfter]);
+
+  const ready = secondsLeft === 0;
+
+  return (
+    <div role="status" aria-live="polite">
+      <Alert variant="warning" title="Rate limit reached" icon={<ClockIcon className="w-5 h-5" />}>
+        {secondsLeft != null
+          ? `AI requests are limited ΓÇö retry in ${secondsLeft}s.`
+          : "AI requests are limited right now. Try again shortly."}
+        {onRetry && secondsLeft === 0 && (
+          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
+            Try again
+          </Button>
+        )}
+      </Alert>
+      {!ready && secondsLeft != null && <span className="sr-only">{secondsLeft}s remaining</span>}
+    </div>
+  );
+};
diff --git a/frontend/src/components/common/QuotaNotice.test.jsx b/frontend/src/components/common/QuotaNotice.test.jsx
new file mode 100644
index 0000000..2279b81
--- /dev/null
+++ b/frontend/src/components/common/QuotaNotice.test.jsx
@@ -0,0 +1,27 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { render, screen, act, fireEvent } from "@testing-library/react";
+import { QuotaNotice } from "./QuotaNotice";
+
+describe("QuotaNotice", () => {
+  beforeEach(() => vi.useFakeTimers());
+  afterEach(() => vi.useRealTimers());
+
+  it("counts down from retryAfter then enables retry", () => {
+    const onRetry = vi.fn();
+    render(<QuotaNotice retryAfter={3} onRetry={onRetry} />);
+    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
+    expect(screen.getByText(/retry in 3s/i)).toBeInTheDocument();
+    act(() => vi.advanceTimersByTime(1000));
+    expect(screen.getByText(/retry in 2s/i)).toBeInTheDocument();
+    act(() => vi.advanceTimersByTime(2000));
+    expect(screen.getByRole("button", { name: /try again/i })).not.toBeDisabled();
+    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
+    expect(onRetry).toHaveBeenCalledTimes(1);
+  });
+
+  it("indeterminate when retryAfter is null", () => {
+    render(<QuotaNotice retryAfter={null} />);
+    expect(screen.getByText(/rate limit reached/i)).toBeInTheDocument();
+    expect(screen.queryByRole("button")).toBeNull();
+  });
+});
diff --git a/frontend/src/stories/AIStateBlock.stories.jsx b/frontend/src/stories/AIStateBlock.stories.jsx
new file mode 100644
index 0000000..4cc1d0d
--- /dev/null
+++ b/frontend/src/stories/AIStateBlock.stories.jsx
@@ -0,0 +1,33 @@
+import { AIStateBlock } from "../components/common/AIStateBlock";
+
+export default {
+  title: "AI/AIStateBlock",
+  component: AIStateBlock,
+  argTypes: {
+    variant: {
+      control: "select",
+      options: ["loading", "empty", "error", "degraded", "rate_limited", "disabled"],
+    },
+    title: { control: "text" },
+    description: { control: "text" },
+    detail: { control: "text" },
+  },
+};
+
+export const Loading = { args: { variant: "loading", title: "Analyzing scan data..." } };
+export const Empty = { args: { variant: "empty", title: "No results" } };
+export const ErrorWithRetry = {
+  args: {
+    variant: "error",
+    title: "Connection lost",
+    detail: "stream ended mid-answer",
+    onRetry: () => {},
+  },
+};
+export const Degraded = {
+  args: { variant: "degraded", description: "Falling back to the smaller model." },
+};
+export const Disabled = {
+  args: { variant: "disabled", description: "Investigate agent is disabled." },
+};
+export const RateLimited = { args: { variant: "rate_limited", quotaRetryAfter: 30 } };
diff --git a/frontend/src/stories/QuotaNotice.stories.jsx b/frontend/src/stories/QuotaNotice.stories.jsx
new file mode 100644
index 0000000..995d5a8
--- /dev/null
+++ b/frontend/src/stories/QuotaNotice.stories.jsx
@@ -0,0 +1,12 @@
+import { QuotaNotice } from "../components/common/QuotaNotice";
+
+export default {
+  title: "AI/QuotaNotice",
+  component: QuotaNotice,
+  argTypes: {
+    retryAfter: { control: "number" },
+  },
+};
+
+export const WithCountdown = { args: { retryAfter: 30, onRetry: () => {} } };
+export const Indeterminate = { args: { retryAfter: null } };
