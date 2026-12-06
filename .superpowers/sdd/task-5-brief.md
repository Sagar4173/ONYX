### Task 5: Frontend — `AnimatedCounter` decimals + reduced-motion instant swap

**Files:**
- Modify: `frontend/src/components/ui/StyleComponents.jsx:557-612` (`AnimatedCounter`)
- Test: create `frontend/src/components/ui/AnimatedCounter.test.jsx`

**Interfaces:**
- Consumes: existing `AnimatedCounter` (used by `StatCard` with `suffix`/`animated` — behavior for those callers must be byte-equivalent when reduced-motion is off).
- Produces: `AnimatedCounter({ value, duration, suffix, decimals = 0 })`. New: (a) `decimals > 0` renders fixed-point **and** tweens without `Math.floor` (final value e.g. `87.2`, never `87.0`); (b) when `prefers-reduced-motion: reduce` matches → **instant swap** (renders final value, no tween, no zero-frame). Reduced-motion detection is a local jsdom-safe helper (`window.matchMedia` `typeof`-guarded) re-read on every render — deliberately not framer's hook, so tests control it via a `window.matchMedia` stub and `StatCard` tests are unaffected (jsdom/no-stub → `false` → existing path). Global framer layout animations remain covered by `MotionConfig reducedMotion="user"` (plan 1, `App.jsx`) + the `index.css` media query.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/ui/AnimatedCounter.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { AnimatedCounter } from "./StyleComponents";

const originalMatchMedia = window.matchMedia;

function stubReducedMotion(matches) {
  window.matchMedia = vi.fn().mockImplementation((media) => ({
    matches,
    media,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
  }));
}

beforeEach(() => stubReducedMotion(false));
afterEach(() => {
  window.matchMedia = originalMatchMedia;
});

describe("AnimatedCounter", () => {
  it("swaps instantly to the final decimal value under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value={87.2} decimals={1} />);
    expect(screen.getByText("87.2")).toBeInTheDocument();
  });

  it("starts from 0 and animates when motion is allowed", () => {
    render(<AnimatedCounter value={5} decimals={0} />);
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("renders non-numeric strings as-is under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value="Loading" />);
    expect(screen.getByText("Loading")).toBeInTheDocument();
  });

  it("keeps percent-style values intact under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value="42%" />);
    expect(screen.getByText("42%")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`
Expected: FAIL — reduced-motion cases render `0` (tween path starts at 0; no instant swap).

- [ ] **Step 3: Implement** — in `frontend/src/components/ui/StyleComponents.jsx`:

(a) Add a module-level helper just above `AnimatedCounter` (line ~556):

```js
const prefersReducedMotion = () =>
  typeof window !== "undefined" &&
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
```

(b) Replace the whole `AnimatedCounter` (lines 557-612) with:

```jsx
export const AnimatedCounter = ({ value, duration = 1000, suffix = "", decimals = 0 }) => {
  const reduceMotion = prefersReducedMotion();
  const [count, setCount] = React.useState(0);
  const countRef = React.useRef(null);
  const hasAnimated = React.useRef(false);
  const shouldAnimate = suffix !== "";

  React.useEffect(() => {
    const numValue = typeof value === "string" ? parseFloat(value) : value;
    if (isNaN(numValue)) {
      setCount(value);
      return;
    }
    if (reduceMotion) {
      setCount(numValue);
      return;
    }

    const animate = () => {
      const end = numValue;
      const startTime = Date.now();

      const frame = () => {
        const elapsed = Date.now() - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const easeOut = 1 - Math.pow(1 - progress, 4);
        const next = easeOut * end;
        setCount(decimals > 0 ? Number(next.toFixed(decimals)) : Math.floor(next));
        if (progress < 1) requestAnimationFrame(frame);
      };
      frame();
    };

    if (shouldAnimate) {
      if (countRef.current) {
        const observer = new IntersectionObserver(
          (entries) => {
            if (entries[0].isIntersecting && !hasAnimated.current) {
              hasAnimated.current = true;
              animate();
            }
          },
          { threshold: 0.5 }
        );
        observer.observe(countRef.current);
        return () => observer.disconnect();
      }
    } else {
      animate();
    }
  }, [value, duration, shouldAnimate, reduceMotion, decimals]);

  const renderDisplay = () => {
    if (reduceMotion) {
      if (typeof value === "number") {
        return decimals > 0 ? value.toFixed(decimals) : value.toLocaleString();
      }
      return value;
    }
    if (typeof value === "string" && value.includes("%")) {
      return `${count}%`;
    }
    if (typeof count === "number") {
      return decimals > 0 ? count.toFixed(decimals) : count.toLocaleString();
    }
    return count;
  };

  return (
    <span ref={countRef}>
      {renderDisplay()}
      {suffix}
    </span>
  );
};
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`
Expected: PASS (4 tests).

Run: `cmd /c npm test -- src/styles/ src/components/ui/`
Expected: PASS — `StatCard`/`Badge`/`Modal` etc. unchanged (motion-allowed path equivalent; jsdom default resolves `matches: false`).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/ui/StyleComponents.jsx frontend/src/components/ui/AnimatedCounter.test.jsx
git commit -m "feat: AnimatedCounter decimals with reduced-motion swap"
```

---
