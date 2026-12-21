# ONYX Public Experience — "The Aperture" (Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. In this repository, Build owns every edit; specialist agents are advisory only. Work directly on `master` and never stage the untracked alert files listed in Global Constraints.

**Goal:** Replace ONYX's public landing page with the approved "Aperture" editorial experience and add a shared six-intent Quick Start and deep-link anchors to `DocumentationPage`, without changing backend contracts, auth behavior, or the authenticated app.

**Architecture:** Pure data modules (`landingContent.js`, `fieldManualData.js`) and pure scroll-to-visual logic (`apertureState.js`) feed focused marketing sections. A single lazy Three.js scene (`apertureScene.js` + `ApertureCanvas.jsx`) mounts only in the Evidence Flow sticky stage on qualifying desktops; committed WebP stills power the hero, stacked layouts, and every fallback. New sections are built alongside the legacy page and switched over only after tests and browser review pass.

**Tech Stack:** React 18, React Router 7, Tailwind CSS, Framer Motion (existing), Heroicons (existing), Vitest + Testing Library, Playwright, Vite, Three.js (`three` — the only new runtime dependency, dynamically imported).

**Spec:** `docs/superpowers/specs/2026-12-21-onyx-aperture-public-experience-design.md` (Approved — 2026-12-21; do not modify).

## Global Constraints

- Work on `master`; do not create a worktree. Build owns all edits; specialists are read-only/advisory.
- Never stage or commit `code-scanning-alerts.csv`, `codeql-open-alerts-96c0f11.json`, `codeql-open-alerts-e3975a2.json`, or `codeql-open-alerts.json`.
- Preserve `docs/superpowers/specs/2026-12-18-source-first-project-setup-design.md` unchanged.
- No backend, API, CLI, MCP, deploy, auth-flow, route, or authenticated-app changes. No new runtime data requests beyond `GET /api/stats/public`.
- One new runtime dependency only: `three`; imported only by the lazy `apertureScene.js` chunk.
- Copy rules: exact product truth, no fictional customers/logos/testimonials/certifications/uptime/usage; framework mappings explicitly "not a certification, audit opinion, or compliance guarantee"; missing scanner binaries are skipped; AI is optional with deterministic scores in code; GitHub OAuth is optional and read-only in use; secret workflow copy says ONYX "never validates, rotates, or revokes a credential". No emoji glyphs in UI.
- Palette: existing Obsidian & Brass tokens unchanged. Add scoped paper tokens only: `--onyx-paper: #ece7dc`, `--onyx-paper-raised: #f4f0e7`, `--onyx-ink: #141413`, `--onyx-ink-muted: #55514a`, `--onyx-ink-line: rgba(20, 20, 19, 0.14)`, `--onyx-brass-ink: #6f5015`, `--onyx-paper-jade: #2f6b45`, `--onyx-paper-crimson: #9c3c34`. Never use `--onyx-mute` for body/small labels; never use `--onyx-brass` as text on paper.
- Shared Field Manual data: `fieldManualData.js` exports six fixed intents; commands are fixed strings; clipboard writes only those strings; failure announces `Copy failed — select the command to copy`.
- Legacy hashes rewrite before scrolling: `#features`→`#product`, `#scanners`→`#coverage`, `#integrations`→`#product`, `#why-onyx`→`#coverage`, `#contact`→`#start`; `#pricing` and unknown hashes untouched.
- Motion: `MotionConfig reducedMotion="user"` stays; no auto-rotating carousels/timers; sticky Evidence Flow only at width ≥1024 px, height ≥600 px, `prefers-reduced-motion: no-preference`, and WebGL2 available. WebGL canvas never mounts/imports in mobile, short, reduced-motion, or failed-probe modes.
- Image budgets: hero poster ≤120 KB, each of four stage stills ≤110 KB (≤560 KB total). Initial landing route JS+CSS increase ≤20 KB gzip; lazy aperture chunk ≤220 KB gzip; hero shows poster only.
- Verification from `frontend/`: `npm test -- --reporter=dot`, `npm run lint`, `npm run format:check`, `npm run build`, `npm audit --omit=dev`.
- Browser labels/targets: 44 px minimum interactive targets, visible focus rings, semantic headings, skip link to `#main-content`, `aria-live="polite"` copy statuses, no horizontal overflow at 320 px or 200% zoom.
- Keep live deploy untouched until final push; monitor GitHub Actions and Oracle auto-deploy, then verify `https://onyx.ajuna.website/health`.

## Measured Baseline (2026-12-21, before implementation)

`npm run build` from `frontend/` succeeded with the existing "chunks larger than 500 kB" warning:

- `dist/assets/marketing-B7H4SSuc.js`: 146,699 B minified / 36,318 B gzip (current lazy marketing chunk)
- `dist/assets/index-XFWUqARL.css`: 122,144 B minified / 22,758 B gzip
- All JS+CSS in `dist/assets`: 2,861,056 B / 849,788 B gzip across all routes
- Existing test baseline before this work: 87 files / 603 tests passing.

Record final landed route requests and compare against the marketing chunk + CSS gzip baseline in Task 11.

---

### Task 1: Shared content, Field Manual data, paper tokens, and contrast guards

**Files:**
- Create: `frontend/src/components/marketing/landingContent.js`
- Create: `frontend/src/components/marketing/fieldManualData.js`
- Create: `frontend/src/components/marketing/landingContent.test.js`
- Create: `frontend/src/components/marketing/fieldManualData.test.js`
- Create: `frontend/src/components/marketing/paletteContrast.test.js`
- Modify: `frontend/src/index.css` (append paper tokens/utilities and skip link near the end; do not change existing tokens)

**Interfaces:**
- `landingContent.js` exports `LEGACY_HASH_MAP`, `mapLegacyHash(hash)`, `HERO_COMMAND`, `heroFacts`, `scannerCategories`, `apertureActs`, `productPlates`, `honestLimits`, `aggregateFields`, `frameworkDisclaimer`.
- `fieldManualData.js` exports `fieldManualIntents` (array of `{ id, label, role, title, description, prerequisites: string[], commands: [{ id, label, code, note? }], outcome, docsHrefs: [{ label, href }] }`). Imported later by `FieldManualSection` and `DocumentationPage`.

- [ ] **Step 1: Write the failing data and contrast tests**

Create `frontend/src/components/marketing/landingContent.test.js`:

```js
import { describe, expect, it } from "vitest";
import {
  LEGACY_HASH_MAP,
  aggregateFields,
  apertureActs,
  frameworkDisclaimer,
  heroFacts,
  honestLimits,
  mapLegacyHash,
  productPlates,
  scannerCategories,
} from "./landingContent";

describe("landing content", () => {
  it("maps only the approved legacy hashes", () => {
    expect(LEGACY_HASH_MAP).toEqual({
      features: "product",
      scanners: "coverage",
      integrations: "product",
      "why-onyx": "coverage",
      contact: "start",
    });
    expect(mapLegacyHash("#features")).toBe("product");
    expect(mapLegacyHash("#contact")).toBe("start");
    expect(mapLegacyHash("#pricing")).toBeNull();
    expect(mapLegacyHash("#unknown")).toBeNull();
  });

  it("defines four aperture acts with the approved stages and plates", () => {
    expect(apertureActs.map((act) => act.stage)).toEqual([
      "SIGNAL",
      "SCAN",
      "EVIDENCE",
      "GATE",
    ]);
    expect(apertureActs.map((act) => act.plate)).toEqual([
      "source",
      "scan",
      "evidence",
      "gate",
    ]);
    expect(apertureActs.map((act) => act.title)).toEqual([
      "Start with the source.",
      "Fourteen integrations. One schema.",
      "A finding keeps its receipt.",
      "Only changed code can block a merge.",
    ]);
    expect(apertureActs.every((act) => act.copy.split(". ").length >= 2)).toBe(true);
  });

  it("keeps product proof, limits, and aggregate fields honest and complete", () => {
    expect(productPlates).toHaveLength(4);
    expect(productPlates.map((plate) => plate.id)).toEqual([
      "source-first",
      "evidence-attached",
      "gate-workflow",
      "safe-defaults",
    ]);
    expect(honestLimits).toHaveLength(4);
    expect(honestLimits.join(" ")).toMatch(/skipped/i);
    expect(honestLimits.join(" ")).toMatch(/deterministic risk\/security scores/i);
    expect(aggregateFields.map((field) => field.key)).toEqual([
      "total_scans",
      "total_vulnerabilities",
      "total_users",
      "uptime_percentage",
    ]);
    expect(frameworkDisclaimer).toBe(
      "Mapped controls support your own review and reporting. They are not a certification, audit opinion, or compliance guarantee."
    );
    expect(heroFacts).toHaveLength(4);
    expect(scannerCategories).toEqual(["SAST", "Secrets", "SCA", "Container", "DAST", "IaC"]);
  });
});
```

Create `frontend/src/components/marketing/fieldManualData.test.js`:

```js
import { describe, expect, it } from "vitest";
import { fieldManualIntents } from "./fieldManualData";

const byId = Object.fromEntries(fieldManualIntents.map((intent) => [intent.id, intent]));

describe("field manual data", () => {
  it("contains the six intents in order with labels and docs anchors", () => {
    expect(fieldManualIntents.map((intent) => intent.id)).toEqual([
      "before-push",
      "pull-request",
      "ci-pipeline",
      "local-fix",
      "mcp",
      "self-host",
    ]);
    expect(fieldManualIntents.map((intent) => intent.label)).toEqual([
      "Before I push",
      "On every PR",
      "In my CI",
      "Fix locally",
      "With an AI agent",
      "Self-host",
    ]);
    for (const intent of fieldManualIntents) {
      expect(intent.title).toBeTruthy();
      expect(intent.description).toBeTruthy();
      expect(intent.prerequisites.length).toBeGreaterThan(0);
      expect(intent.commands.length).toBeGreaterThan(0);
      expect(intent.outcome).toBeTruthy();
      expect(intent.docsHrefs.length).toBeGreaterThan(0);
      expect(intent.docsHrefs.every((link) => link.href.startsWith("/documentation#"))).toBe(
        true
      );
    }
  });

  it("uses the approved fixed command strings", () => {
    expect(byId["before-push"].commands.map((command) => command.code)).toEqual([
      "python -m cli.onyx scan --path .",
      "python -m cli.onyx scan --path . --staged",
      "python -m cli.onyx hooks install --path .",
    ]);
    expect(byId["pull-request"].commands[0].code).toBe(
      'python -m cli.onyx gate --repository "$BASE_REPO" --head-repository "$HEAD_REPO" --base-sha "$BASE_SHA" --head-sha "$HEAD_SHA"'
    );
    expect(byId["pull-request"].commands[1].code).toContain("--sarif onyx.sarif");
    expect(byId["ci-pipeline"].commands[0].code).toContain(
      '-d \'{"repository_url":"https://github.com/acme/app","base_sha":"<base-sha>","head_sha":"<head-sha>"}\''
    );
    expect(byId["ci-pipeline"].commands[2].code).toContain("/sarif");
    expect(byId["local-fix"].commands.map((command) => command.code)).toEqual([
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py",
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply",
      "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply --run-tests",
    ]);
    expect(byId.mcp.commands[0].code).toBe("python -m cli.onyx mcp");
    expect(byId.mcp.commands[1].code).toContain('"mcpServers"');
    expect(byId.mcp.commands[1].code).toContain("<your ONYX API token>");
    expect(byId["self-host"].commands.map((command) => command.code)).toEqual([
      "git clone https://github.com/Sagar4173/ONYX.git",
      "cd ONYX",
      "cp backend/.env.example backend/.env",
      "docker compose up -d --build",
    ]);
  });

  it("documents every required docs anchor and never uses a real-looking token", () => {
    const anchors = fieldManualIntents.flatMap((intent) =>
      intent.docsHrefs.map((link) => link.href.replace("/documentation#", ""))
    );
    expect(new Set(anchors)).toEqual(
      new Set([
        "local-scan",
        "pre-push-hook",
        "pr-gate",
        "ci-gate-api",
        "local-fix",
        "mcp",
        "self-host",
      ])
    );
    expect(JSON.stringify(fieldManualIntents)).not.toMatch(/sk_live_|ghp_[A-Za-z0-9]{20,}/);
  });
});
```

Create `frontend/src/components/marketing/paletteContrast.test.js`:

```js
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync(new URL("../../index.css", import.meta.url), "utf8");
const tokens = Object.fromEntries(
  [...css.matchAll(/--onyx-([a-z-]+):\s*([^;]+);/g)].map((match) => [
    match[1],
    match[2].trim(),
  ])
);

const channel = (value) => {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const luminance = (hex) => {
  const clean = hex.replace("#", "");
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
};
const contrast = (fg, bg) => {
  const a = luminance(tokens[fg]);
  const b = luminance(tokens[bg]);
  const light = Math.max(a, b);
  const dark = Math.min(a, b);
  return (light + 0.05) / (dark + 0.05);
};

describe("ONYX palette contrast", () => {
  it("defines the approved paper tokens", () => {
    expect(tokens.paper).toBe("#ece7dc");
    expect(tokens["paper-raised"]).toBe("#f4f0e7");
    expect(tokens.ink).toBe("#141413");
    expect(tokens["ink-muted"]).toBe("#55514a");
    expect(tokens["brass-ink"]).toBe("#6f5015");
    expect(tokens["paper-jade"]).toBe("#2f6b45");
    expect(tokens["paper-crimson"]).toBe("#9c3c34");
  });

  it.each([
    ["bone", "canvas"],
    ["fog", "canvas"],
    ["bone", "surface"],
    ["fog", "surface"],
    ["brass", "canvas"],
    ["brass", "surface"],
    ["ink", "paper"],
    ["ink-muted", "paper"],
    ["ink", "paper-raised"],
    ["ink-muted", "paper-raised"],
    ["brass-ink", "paper"],
    ["paper-jade", "paper"],
    ["paper-crimson", "paper"],
  ])("keeps %s on %s at 4.5:1 or better", (fg, bg) => {
    expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5);
  });

  it("restricts mute to large text/marks: at least 3:1 and below body contrast", () => {
    expect(contrast("mute", "canvas")).toBeGreaterThanOrEqual(3);
    expect(contrast("mute", "canvas")).toBeLessThan(4.5);
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run from `frontend/`: `npx vitest run src/components/marketing/landingContent.test.js src/components/marketing/fieldManualData.test.js src/components/marketing/paletteContrast.test.js`
Expected: FAIL — `landingContent.js` and `fieldManualData.js` do not exist; paper tokens are undefined.

- [ ] **Step 3: Create `landingContent.js`**

```js
export const LEGACY_HASH_MAP = Object.freeze({
  features: "product",
  scanners: "coverage",
  integrations: "product",
  "why-onyx": "coverage",
  contact: "start",
});

export function mapLegacyHash(hash) {
  const raw = String(hash ?? "").replace(/^#/, "");
  return LEGACY_HASH_MAP[raw] ?? null;
}

export const HERO_COMMAND = "python -m cli.onyx scan --path .";

export const heroFacts = [
  "14 scanner integrations",
  "gate-v1 · changed files only",
  "SARIF 2.1.0 export",
  "Self-hostable",
];

export const scannerCategories = ["SAST", "Secrets", "SCA", "Container", "DAST", "IaC"];

export const apertureActs = [
  {
    id: "signal",
    index: "01",
    stage: "SIGNAL",
    title: "Start with the source.",
    copy: "Point ONYX at a repository and branch. Connect GitHub read-only for private repositories, or supply a token only when the host requires one.",
    plate: "source",
    stillAlt:
      "Illustrative aperture lens closed over a dim source plane with repository fields in the Signal state.",
  },
  {
    id: "scan",
    index: "02",
    stage: "SCAN",
    title: "Fourteen integrations. One schema.",
    copy: "SAST, secrets, SCA, DAST, container, and IaC checks run in parallel. Missing binaries are reported as skipped, never silently replaced.",
    plate: "scan",
    stillAlt:
      "Illustrative aperture lens opening across scanner progress rows in the Scan state.",
  },
  {
    id: "evidence",
    index: "03",
    stage: "EVIDENCE",
    title: "A finding keeps its receipt.",
    copy: "Scanner, rule, file and line, and CWE context stay attached to each finding. Human secret-response updates record the owner, evidence notes, and a separate audit event whose hash can be verified.",
    plate: "evidence",
    stillAlt:
      "Illustrative aperture lens fully open over code lines and three severity nodes in the Evidence state.",
  },
  {
    id: "gate",
    index: "04",
    stage: "GATE",
    title: "Only changed code can block a merge.",
    copy: "gate-v1 scans changed files, fails new critical and high findings by default, and exports SARIF 2.1.0. Validated local fixes are proposed, re-scanned, and restored if verification fails.",
    plate: "gate",
    stillAlt:
      "Illustrative aperture lens stopped down with a sealed brass ring in the Gate state.",
  },
];

export const productPlates = [
  {
    id: "source-first",
    type: "source",
    index: "01",
    eyebrow: "Source first",
    title: "Point ONYX at a repository.",
    copy: "New Project starts with repository URL, branch, visibility, and a deterministic category suggestion you can replace. Connect GitHub read-only for a searchable connected-repository picker; manual tokens stay available when the host requires them.",
  },
  {
    id: "evidence-attached",
    type: "evidence",
    index: "02",
    eyebrow: "Evidence attached",
    title: "A finding is more than a line number.",
    copy: "Scanner, rule, location, CWE, and compliance mappings stay attached to the finding. Secret responses move through five human states with an owner, bounded evidence notes, and a timeline; each response update records a separate hash-verifiable audit event. ONYX never validates, rotates, or revokes a credential.",
  },
  {
    id: "gate-workflow",
    type: "gate",
    index: "03",
    eyebrow: "Gate that fits the workflow",
    title: "A verdict where the work happens.",
    copy: "Use gate-v1 as a GitHub App check run, a GitHub Actions step, or the gate API. It scans changed files only, fails new critical and high findings by default, exports SARIF 2.1.0, proposes validated local fixes, and keeps hosted auto-fix approval-gated.",
  },
  {
    id: "safe-defaults",
    type: "mechanics",
    index: "04",
    eyebrow: "Safe defaults, honest limits",
    title: "Security we can defend.",
    copy: "API tokens are SHA-256 hashed, scoped, and optionally IP-allowlisted; stored integration credentials use enc:v1 field encryption and Jira URLs pass an SSRF guard. GitHub OAuth is optional and read-only in how ONYX uses it; AI narrative is optional with deterministic scores in code and graceful fallback.",
  },
];

export const honestLimits = [
  "Missing scanner binaries are skipped and omitted from scanners_used.",
  "If no scanner is available, the scan records an error and exits 2 unless --allow-scan-errors is used; the PR gate fails closed by default.",
  "Local fixes are validated by re-scan and optional tests; dependency findings are not edited locally.",
  "AI narratives and enrichment are optional and provider-dependent; deterministic risk/security scores stay in code.",
];

export const aggregateFields = [
  { key: "total_scans", label: "Scans completed" },
  { key: "total_vulnerabilities", label: "Findings recorded" },
  { key: "total_users", label: "Registered users" },
  { key: "uptime_percentage", label: "Platform uptime", suffix: "%" },
];

export const frameworkDisclaimer =
  "Mapped controls support your own review and reporting. They are not a certification, audit opinion, or compliance guarantee.";
```

- [ ] **Step 4: Create `fieldManualData.js`**

```js
const MCP_CONFIG = `{
  "mcpServers": {
    "onyx": {
      "command": "/path/to/onyx/backend/.venv/bin/python",
      "args": ["-m", "cli.onyx", "mcp"],
      "env": {
        "PYTHONPATH": "/path/to/onyx/backend",
        "ONYX_API_URL": "https://onyx.example.com",
        "ONYX_API_TOKEN": "<your ONYX API token>"
      }
    }
  }
}`;

const GATE_COMMAND =
  'python -m cli.onyx gate --repository "$BASE_REPO" --head-repository "$HEAD_REPO" --base-sha "$BASE_SHA" --head-sha "$HEAD_SHA"';

export const fieldManualIntents = [
  {
    id: "before-push",
    label: "Before I push",
    role: "Local scan and pre-push hook.",
    title: "Scan before you push.",
    description:
      "Scan the working tree locally before pushing. The pre-push hook embeds your backend and interpreter paths and runs the same scan before git accepts the push.",
    prerequisites: [
      "Run from the ONYX backend/ directory with its Python environment, backend dependencies, and scanner binaries on PATH. No API token is required.",
      "Scans reflect the working tree, so commit or stash unrelated changes first.",
    ],
    commands: [
      {
        id: "scan",
        label: "Working tree scan",
        code: "python -m cli.onyx scan --path .",
      },
      {
        id: "scan-staged",
        label: "Staged-only scan",
        code: "python -m cli.onyx scan --path . --staged",
      },
      {
        id: "hooks-install",
        label: "Install pre-push hook",
        code: "python -m cli.onyx hooks install --path .",
      },
    ],
    outcome:
      "Exit 0 passed, 1 blocking findings (default critical,high), 2 scan or input error. Missing binaries are skipped; if none are available the scan exits 2 unless --allow-scan-errors is passed. The pre-push hook embeds the backend and interpreter paths.",
    docsHrefs: [
      { label: "Local scan reference", href: "/documentation#local-scan" },
      { label: "Pre-push hook reference", href: "/documentation#pre-push-hook" },
    ],
  },
  {
    id: "pull-request",
    label: "On every PR",
    role: "gate-v1 from CI or a GitHub App check.",
    title: "Gate every pull request.",
    description:
      "Run the changed-files gate from CI against exact base and head commits. GitHub App check runs provide the same gate without a workflow.",
    prerequisites: [
      "Run from backend/ in CI with ONYX_API_URL and ONYX_API_TOKEN (write:gate). Workflows check out a pinned ONYX ref; GitHub App check runs are the no-workflow alternative.",
    ],
    commands: [
      { id: "gate", label: "Run gate-v1", code: GATE_COMMAND },
      { id: "gate-sarif", label: "Run gate-v1 with SARIF", code: `${GATE_COMMAND} --sarif onyx.sarif` },
    ],
    outcome:
      "Exit 0 passed, 1 failed, 2 scan, network, auth, or input error.",
    docsHrefs: [{ label: "PR gate reference", href: "/documentation#pr-gate" }],
  },
  {
    id: "ci-pipeline",
    label: "In my CI",
    role: "Call the gate API and download SARIF.",
    title: "Call the gate from any CI.",
    description:
      "Create a gate run from any CI with the API, then poll its result. Download SARIF 2.1.0 once the run is terminal.",
    prerequisites: [
      "Needs write:gate to create a run; reads accept read:gate or write:gate. Replace <base-sha> and <head-sha> with real commit SHAs.",
    ],
    commands: [
      {
        id: "create",
        label: "Create gate run",
        code: 'curl -X POST "$ONYX_API_URL/api/ci/gate" -H "Authorization: Bearer $ONYX_API_TOKEN" -H "Content-Type: application/json" -d \'{"repository_url":"https://github.com/acme/app","base_sha":"<base-sha>","head_sha":"<head-sha>"}\'',
      },
      {
        id: "poll",
        label: "Read gate run",
        code: 'curl "$ONYX_API_URL/api/ci/gate/$GATE_ID" -H "Authorization: Bearer $ONYX_API_TOKEN"',
      },
      {
        id: "sarif",
        label: "Download SARIF 2.1.0",
        code: 'curl "$ONYX_API_URL/api/ci/gate/$GATE_ID/sarif" -H "Authorization: Bearer $ONYX_API_TOKEN" -o onyx.sarif',
      },
    ],
    outcome:
      "202 creates or resets a run; 200 reuses an existing run. Poll the gate_id; SARIF is application/sarif+json and returns 409 until the run is terminal.",
    docsHrefs: [{ label: "CI gate API reference", href: "/documentation#ci-gate-api" }],
  },
  {
    id: "local-fix",
    label: "Fix locally",
    role: "Propose, verify, then apply a local patch.",
    title: "Propose a fix. Prove it. Then write.",
    description:
      "Propose a local patch, inspect the diff, then apply and verify it. ONYX re-scans the file and restores the original bytes if verification fails.",
    prerequisites: [
      "Needs backend environment and a configured AI provider (provider keys in backend/.env, or Ollama via AI_PROVIDER=ollama). The finding must match a fresh local scan.",
      "Dry run prints the diff; --apply writes atomically, re-scans, and restores the original bytes if verification fails. --run-tests requires --apply and runs repository tests without a shell. Dependency findings are not edited by local fix.",
    ],
    commands: [
      {
        id: "fix-dry",
        label: "Propose a fix",
        code: "python -m cli.onyx fix --path . --rule-id B101 --file app.py",
      },
      {
        id: "fix-apply",
        label: "Apply and re-scan",
        code: "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply",
      },
      {
        id: "fix-tests",
        label: "Apply with repository tests",
        code: "python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply --run-tests",
      },
    ],
    outcome:
      "Exit 0 proposed/verified, 1 rejected and restored, 2 scan/config/selection/agent error. Batch: --all --max-fixes 3 --apply.",
    docsHrefs: [{ label: "Local fix reference", href: "/documentation#local-fix" }],
  },
  {
    id: "mcp",
    label: "With an AI agent",
    role: "Expose ONYX tools over stdio MCP.",
    title: "Give your agent the evidence tools.",
    description:
      "Expose ONYX's local scan and fix tools plus API tools to an MCP client over stdio. Store tokens in the MCP client's secret storage.",
    prerequisites: [
      "Local scan and fix tools need no token, but need backend dependencies and scanner binaries. API tools use ONYX_API_URL and ONYX_API_TOKEN; creating a gate needs write:gate, reading gate results accepts read:gate or write:gate. Test execution is intentionally not exposed over MCP.",
    ],
    commands: [
      { id: "mcp-start", label: "Start MCP server", code: "python -m cli.onyx mcp" },
      { id: "mcp-config", label: "MCP client configuration", code: MCP_CONFIG },
    ],
    outcome:
      "The server runs over stdio. Test execution is intentionally not exposed over MCP.",
    docsHrefs: [{ label: "MCP reference", href: "/documentation#mcp" }],
  },
  {
    id: "self-host",
    label: "Self-host",
    role: "Run the whole stack with Docker Compose.",
    title: "Run the whole platform yourself.",
    description:
      "Run the same stack on your own infrastructure with Docker Compose. Edit backend/.env before starting the stack.",
    prerequisites: [
      "Docker with Compose. Edit backend/.env before starting (at least SECRET_KEY, MONGODB_URI, FRONTEND_URL); the Compose stack includes MongoDB, Redis, and Ollama services. Cloud AI keys can replace local Ollama. No paid tiers.",
    ],
    commands: [
      { id: "clone", label: "Clone repository", code: "git clone https://github.com/Sagar4173/ONYX.git" },
      { id: "cd", label: "Enter repository", code: "cd ONYX" },
      { id: "env", label: "Create backend environment file", code: "cp backend/.env.example backend/.env" },
      { id: "compose", label: "Start the stack", code: "docker compose up -d --build" },
    ],
    outcome:
      "Full details live in docs/INSTALLATION.md; hosted Oracle notes live in deploy/oracle/README.md.",
    docsHrefs: [{ label: "Self-host reference", href: "/documentation#self-host" }],
  },
];
```

- [ ] **Step 5: Add paper tokens, skip link, and scoped paper helpers to `frontend/src/index.css`**

Append near the end of `frontend/src/index.css` (do not modify the existing `:root` tokens):

```css
/* Aperture paper manual tokens — scoped to the Field Manual and docs Quick Start */
.onyx-paper {
  --onyx-paper: #ece7dc;
  --onyx-paper-raised: #f4f0e7;
  --onyx-ink: #141413;
  --onyx-ink-muted: #55514a;
  --onyx-ink-line: rgba(20, 20, 19, 0.14);
  --onyx-brass-ink: #6f5015;
  --onyx-paper-jade: #2f6b45;
  --onyx-paper-crimson: #9c3c34;
  background-color: var(--onyx-paper);
  color: var(--onyx-ink);
  color-scheme: light;
}

.onyx-paper :where(a, button, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--onyx-brass-ink);
  outline-offset: 2px;
}

.onyx-paper ::selection {
  background: rgba(111, 80, 21, 0.22);
  color: var(--onyx-ink);
}

.paper-card {
  background: var(--onyx-paper-raised);
  border: 1px solid var(--onyx-ink-line);
}

.skip-link {
  position: fixed;
  top: 12px;
  left: 12px;
  z-index: 100;
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  padding: 0 16px;
  border: 1px solid var(--onyx-brass);
  border-radius: 10px;
  background: var(--onyx-canvas);
  color: var(--onyx-bone);
  font-size: 13px;
  transform: translateY(-200%);
  transition: transform 0.15s ease;
}

.skip-link:focus {
  transform: translateY(0);
}
```

- [ ] **Step 6: Run targeted tests and format/lint on changed files**

Run from `frontend/`: `npx vitest run src/components/marketing/landingContent.test.js src/components/marketing/fieldManualData.test.js src/components/marketing/paletteContrast.test.js`
Expected: PASS. If a contrast pair fails, adjust only the new paper token values within the approved values above — do not alter existing Obsidian & Brass tokens. Run `npx prettier --write src/components/marketing/landingContent.js src/components/marketing/fieldManualData.js src/components/marketing/landingContent.test.js src/components/marketing/fieldManualData.test.js src/components/marketing/paletteContrast.test.js` and `npx eslint src/components/marketing/landingContent.js src/components/marketing/fieldManualData.js src/components/marketing/landingContent.test.js src/components/marketing/fieldManualData.test.js src/components/marketing/paletteContrast.test.js`.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/index.css frontend/src/components/marketing/landingContent.js frontend/src/components/marketing/fieldManualData.js frontend/src/components/marketing/landingContent.test.js frontend/src/components/marketing/fieldManualData.test.js frontend/src/components/marketing/paletteContrast.test.js
git commit -m "feat: add aperture content, field manual data, and paper tokens"
```

---

### Task 2: Pure aperture state mapping

**Files:**
- Create: `frontend/src/components/marketing/aperture/apertureState.js`
- Create: `frontend/src/components/marketing/aperture/apertureState.test.js`

**Interfaces:**
- `getApertureState(progress, { reduced = false, stacked = false } = {})` returns exactly `{ stageIndex, stage, openness, focus, sweep, ringTurns, seal, codeVisibility, nodeIntensity }`.
- `stageIndexForProgress(progress)` and `smoothstep(t)` are exported for tests/scene reuse. Stages are `["signal", "scan", "evidence", "gate"]`.

- [ ] **Step 1: Write the failing state test**

```js
import { describe, expect, it } from "vitest";
import { getApertureState, stageIndexForProgress } from "./apertureState";

describe("apertureState", () => {
  it("maps boundaries and clamps out-of-range progress", () => {
    expect([-1, 0, 0.249, 0.25, 0.499, 0.5, 0.749, 0.75, 1, 2].map(stageIndexForProgress)).toEqual([
      0, 0, 0, 1, 1, 2, 2, 3, 3, 3,
    ]);
    expect(getApertureState(-5).stageIndex).toBe(0);
    expect(getApertureState(5).stageIndex).toBe(3);
    expect(getApertureState(Number.NaN).stageIndex).toBe(0);
  });

  it("returns deterministic, finite state with the expected shape", () => {
    const keys = [
      "stageIndex",
      "stage",
      "openness",
      "focus",
      "sweep",
      "ringTurns",
      "seal",
      "codeVisibility",
      "nodeIntensity",
    ];
    const a = getApertureState(0.62);
    const b = getApertureState(0.62);
    expect(Object.keys(a)).toEqual(keys);
    expect(a).toEqual(b);
    expect(a.stage).toBe("evidence");
    for (const value of Object.values(a)) {
      if (typeof value === "number") expect(Number.isFinite(value)).toBe(true);
    }
  });

  it("eases openness to the act targets and keeps each act monotonic", () => {
    expect(getApertureState(0).openness).toBeCloseTo(0.08);
    expect(getApertureState(0.25).openness).toBeCloseTo(0.08);
    expect(getApertureState(0.5).openness).toBeCloseTo(0.65);
    expect(getApertureState(0.75).openness).toBeCloseTo(0.9);
    expect(getApertureState(1).openness).toBeCloseTo(0.45);

    const sample = (from, to) =>
      Array.from({ length: 10 }, (_, index) =>
        getApertureState(from + ((to - from) * index) / 9).openness
      );
    const nonDecreasing = (values) =>
      values.every((value, index) => index === 0 || value >= values[index - 1] - 1e-9);
    expect(nonDecreasing(sample(0, 0.2499))).toBe(true);
    expect(nonDecreasing(sample(0.25, 0.4999))).toBe(true);
    expect(nonDecreasing(sample(0.5, 0.7499))).toBe(true);
    const gate = sample(0.75, 1);
    expect(gate.every((value, index) => index === 0 || value <= gate[index - 1] + 1e-9)).toBe(true);
  });

  it("keeps seal off before Gate and settles seal/openness in Gate", () => {
    expect(getApertureState(0.74).seal).toBe(0);
    expect(getApertureState(0.75).seal).toBe(0);
    expect(getApertureState(0.9).seal).toBeGreaterThan(0);
    expect(getApertureState(1).seal).toBe(1);
    expect(getApertureState(0.1).focus).toBe(0);
    expect(getApertureState(1).focus).toBe(1);
  });

  it("returns static stage targets for reduced motion or stacked mode", () => {
    const state = getApertureState(0.62, { reduced: true });
    expect(state.stageIndex).toBe(2);
    expect(state.openness).toBeCloseTo(0.9);
    expect(state.focus).toBe(1);
    expect(state.sweep).toBe(0);
    expect(state.ringTurns).toBeCloseTo(0.5);
    expect(getApertureState(0.9, { stacked: true }).seal).toBe(1);
  });
});
```

- [ ] **Step 2: Run it to verify failure**

Run: `npx vitest run src/components/marketing/aperture/apertureState.test.js`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement `apertureState.js`**

```js
export const APERTURE_STAGES = ["signal", "scan", "evidence", "gate"];

const clamp01 = (value) => Math.min(1, Math.max(0, value));

export function smoothstep(value) {
  const t = clamp01(value);
  return t * t * (3 - 2 * t);
}

export function stageIndexForProgress(progress) {
  const value = Number.isFinite(progress) ? clamp01(progress) : 0;
  if (value < 0.25) return 0;
  if (value < 0.5) return 1;
  if (value < 0.75) return 2;
  return 3;
}

const OPENNESS = [0.08, 0.65, 0.9, 0.45];
const FOCUS = [0, 0.5, 1, 1];
const RING_TURNS = [0, 0.25, 0.5, 0.75];
const SEAL = [0, 0, 0, 1];
const SWEEP = [0, 1, 1, 1];

const derived = (openness) => ({
  codeVisibility: clamp01((openness - 0.08) / (0.9 - 0.08)),
  nodeIntensity: clamp01((openness - 0.08) / (0.9 - 0.08)),
});

export function getApertureState(progress, { reduced = false, stacked = false } = {}) {
  const value = Number.isFinite(progress) ? clamp01(progress) : 0;
  const stageIndex = stageIndexForProgress(value);
  const local = clamp01((value - stageIndex * 0.25) / 0.25);

  if (reduced || stacked) {
    const stageOpenness = OPENNESS[stageIndex];
    const stageDerived = derived(stageOpenness);
    return {
      stageIndex,
      stage: APERTURE_STAGES[stageIndex],
      openness: stageOpenness,
      focus: FOCUS[stageIndex],
      sweep: 0,
      ringTurns: RING_TURNS[stageIndex],
      seal: SEAL[stageIndex],
      ...stageDerived,
    };
  }

  const eased = smoothstep(local);
  const previous = stageIndex === 0 ? 0 : stageIndex - 1;
  const startOpenness = OPENNESS[previous];
  const openness = startOpenness + (OPENNESS[stageIndex] - startOpenness) * eased;
  const startFocus = FOCUS[previous];
  const focus = startFocus + (FOCUS[stageIndex] - startFocus) * eased;
  const startRing = RING_TURNS[previous];
  const ringTurns = startRing + (RING_TURNS[stageIndex] - startRing) * eased;
  const startSeal = SEAL[previous];
  const seal = startSeal + (SEAL[stageIndex] - startSeal) * eased;
  const startSweep = SWEEP[previous];
  const sweep = startSweep + (SWEEP[stageIndex] - startSweep) * eased;
  const amount = derived(openness);

  return {
    stageIndex,
    stage: APERTURE_STAGES[stageIndex],
    openness,
    focus,
    sweep,
    ringTurns,
    seal,
    ...amount,
  };
}
```

- [ ] **Step 4: Run tests and format, then commit**

Run: `npx vitest run src/components/marketing/aperture/apertureState.test.js`
Expected: PASS. Run Prettier/ESLint on the two files, then:

```bash
git add frontend/src/components/marketing/aperture/apertureState.js frontend/src/components/marketing/aperture/apertureState.test.js
git commit -m "feat: add pure aperture scroll state mapping"
```

---

### Task 3: Shared marketing primitives

**Files:**
- Create: `frontend/src/components/marketing/primitives/CopyButton.jsx`
- Create: `frontend/src/components/marketing/primitives/CodeBlock.jsx`
- Create: `frontend/src/components/marketing/primitives/SectionIntro.jsx`
- Create: `frontend/src/components/marketing/primitives/InstrumentFrame.jsx`
- Create: `frontend/src/components/marketing/primitives/ProductPlate.jsx`
- Create: `frontend/src/components/marketing/primitives/index.js`
- Create: `frontend/src/components/marketing/primitives/primitives.test.jsx`

**Interfaces:**
- `CopyButton({ text, label, className })` writes only the fixed `text` prop, exposes accessible name `Copy ${label}` / `Copied ${label}`, visible and live `Copied`, resets after 2 s, and on failure announces exactly `COPY_FAILED_MESSAGE = "Copy failed — select the command to copy"` without throwing.
- `CodeBlock({ label, code, note })` renders dark command inset with label, `CopyButton`, horizontally scrollable `<pre><code>` (`tabIndex=0`), optional note.
- `SectionIntro({ eyebrow, title, titleId, intro, meta, tone = "dark", className })`.
- `InstrumentFrame({ label, children, className })` renders hairline frame, corner ticks, label, square inner viewport.
- `ProductPlate({ label, children, caption, showNote = true, className })` renders frame + caption + exact microcopy `Illustrative product views · sample data`.

- [ ] **Step 1: Write failing primitive tests**

Create `primitives.test.jsx`:

```jsx
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { CopyButton, COPY_FAILED_MESSAGE } from "./CopyButton";
import CodeBlock from "./CodeBlock";
import SectionIntro from "./SectionIntro";
import InstrumentFrame from "./InstrumentFrame";
import ProductPlate from "./ProductPlate";

const setClipboard = (writeText) => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: writeText === undefined ? undefined : { writeText },
  });
};

afterEach(() => {
  vi.restoreAllMocks();
  setClipboard(undefined);
});

describe("CopyButton", () => {
  it("copies the fixed string, confirms, and uses the contextual accessible name", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    render(<CopyButton text="python -m cli.onyx scan --path ." label="local scan command" />);
    const button = screen.getByRole("button", { name: "Copy local scan command" });
    fireEvent.click(button);
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    await waitFor(() => expect(button).toHaveAccessibleName("Copied local scan command"));
    expect(screen.getByRole("status")).toHaveTextContent("Copied");
  });

  it("handles clipboard rejection without throwing and announces the exact failure", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    render(<CopyButton text="fixed" label="fixed command" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy fixed command" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
    expect(COPY_FAILED_MESSAGE).toBe("Copy failed — select the command to copy");
    expect(screen.getByRole("status")).toHaveTextContent(COPY_FAILED_MESSAGE);
  });

  it("handles a missing clipboard API", async () => {
    setClipboard(undefined);
    render(<CopyButton text="fixed" label="fixed command" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy fixed command" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});

describe("marketing primitives", () => {
  it("renders a code block with an accessible copy control and scrollable code", () => {
    setClipboard(vi.fn().mockResolvedValue(undefined));
    render(<CodeBlock label="Working tree scan" code="python -m cli.onyx scan --path ." note="No token." />);
    expect(screen.getByText("Working tree scan")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy Working tree scan" })).toBeInTheDocument();
    expect(screen.getByText("python -m cli.onyx scan --path .")).toBeInTheDocument();
    expect(screen.getByText("No token.")).toBeInTheDocument();
  });

  it("renders section intro and instrument/product plate semantics", () => {
    const { rerender } = render(
      <SectionIntro eyebrow="EYEBROW" title="Title" titleId="sec-title" intro="Intro copy" meta="Meta copy" />
    );
    expect(screen.getByRole("heading", { level: 2, name: "Title" })).toHaveAttribute("id", "sec-title");
    expect(screen.getByText("Meta copy")).toBeInTheDocument();

    rerender(
      <ProductPlate label="PLATE 01 / SOURCE" caption="Source setup">
        <div>Plate body</div>
      </ProductPlate>
    );
    expect(screen.getByText("PLATE 01 / SOURCE")).toBeInTheDocument();
    expect(screen.getByText("Plate body")).toBeInTheDocument();
    expect(screen.getByText("Illustrative product views · sample data")).toBeInTheDocument();
    expect(screen.getByRole("figure")).toBeInTheDocument();
  });

  it("renders an instrument frame label", () => {
    render(
      <InstrumentFrame label="ONYX / APERTURE / 001">
        <span>Frame body</span>
      </InstrumentFrame>
    );
    expect(screen.getByText("ONYX / APERTURE / 001")).toBeInTheDocument();
    expect(screen.getByText("Frame body")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to confirm failure**

Run: `npx vitest run src/components/marketing/primitives/primitives.test.jsx`
Expected: FAIL — files missing.

- [ ] **Step 3: Implement the primitives**

`CopyButton.jsx`:

```jsx
import { useEffect, useRef, useState } from "react";
import { CheckIcon, ClipboardDocumentIcon } from "@heroicons/react/24/outline";

export const COPY_FAILED_MESSAGE = "Copy failed — select the command to copy";

const CopyButton = ({ text, label, className = "" }) => {
  const [status, setStatus] = useState("idle");
  const timerRef = useRef(null);

  useEffect(() => () => clearTimeout(timerRef.current), []);

  const handleCopy = async () => {
    clearTimeout(timerRef.current);
    try {
      if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(text);
      setStatus("copied");
      timerRef.current = setTimeout(() => setStatus("idle"), 2000);
    } catch {
      setStatus("failed");
    }
  };

  const copied = status === "copied";
  return (
    <span className={`inline-flex flex-wrap items-center gap-2 ${className}`}>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? `Copied ${label}` : `Copy ${label}`}
        className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center gap-2 rounded-onyx border border-[var(--onyx-line-strong)] bg-[var(--onyx-raised)] px-3 font-mono text-[11px] uppercase tracking-[0.12em] text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
      >
        {copied ? (
          <CheckIcon aria-hidden="true" className="h-4 w-4 text-[var(--onyx-jade)]" />
        ) : (
          <ClipboardDocumentIcon aria-hidden="true" className="h-4 w-4 text-[var(--onyx-brass)]" />
        )}
        {copied ? "Copied" : "Copy"}
      </button>
      <span
        role="status"
        aria-live="polite"
        className={status === "failed" ? "text-xs text-[var(--onyx-crimson)]" : "text-xs text-[var(--onyx-jade)]"}
      >
        {copied ? "Copied" : status === "failed" ? COPY_FAILED_MESSAGE : ""}
      </span>
    </span>
  );
};

export default CopyButton;
```

`CodeBlock.jsx`:

```jsx
import CopyButton from "./CopyButton";

const CodeBlock = ({ label, code, note }) => (
  <div className="overflow-hidden rounded-onyx border border-[var(--onyx-line-strong)] bg-[var(--onyx-canvas)]">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--onyx-line)] px-3 py-2">
      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
        {label}
      </span>
      <CopyButton text={code} label={label} />
    </div>
    <pre
      tabIndex={0}
      className="overflow-x-auto px-4 py-4 font-mono text-xs leading-relaxed text-[var(--onyx-bone)]"
    >
      <code>{code}</code>
    </pre>
    {note ? (
      <p className="border-t border-[var(--onyx-line)] px-4 py-3 text-xs text-[var(--onyx-fog)]">
        {note}
      </p>
    ) : null}
  </div>
);

export default CodeBlock;
```

`SectionIntro.jsx`:

```jsx
const SectionIntro = ({
  eyebrow,
  title,
  titleId,
  intro,
  meta,
  tone = "dark",
  className = "",
}) => {
  const paper = tone === "paper";
  return (
    <div className={`max-w-3xl ${className}`}>
      <p
        className={`font-mono text-[10px] uppercase tracking-[0.16em] ${
          paper ? "text-[var(--onyx-brass-ink)]" : "text-[var(--onyx-brass)]"
        }`}
      >
        {eyebrow}
      </p>
      <h2
        id={titleId}
        className={`mt-4 font-display text-[clamp(2.25rem,4.5vw,4rem)] leading-[0.98] tracking-tight ${
          paper ? "text-[var(--onyx-ink)]" : "text-[var(--onyx-bone)]"
        }`}
      >
        {title}
      </h2>
      {intro ? (
        <p
          className={`mt-5 max-w-[62ch] text-[15px] leading-relaxed md:text-base ${
            paper ? "text-[var(--onyx-ink-muted)]" : "text-[var(--onyx-fog)]"
          }`}
        >
          {intro}
        </p>
      ) : null}
      {meta ? (
        <p
          className={`mt-3 font-mono text-[10px] uppercase tracking-[0.12em] ${
            paper ? "text-[var(--onyx-ink-muted)]" : "text-[var(--onyx-fog)]"
          }`}
        >
          {meta}
        </p>
      ) : null}
    </div>
  );
};

export default SectionIntro;
```

`InstrumentFrame.jsx`:

```jsx
const corners = [
  "left-2 top-2 border-l border-t",
  "right-2 top-2 border-r border-t",
  "bottom-2 left-2 border-b border-l",
  "bottom-2 right-2 border-b border-r",
];

const InstrumentFrame = ({ label, children, className = "" }) => (
  <div
    className={`relative rounded-panel border border-[var(--onyx-line-strong)] bg-[var(--onyx-surface)] p-3 ${className}`}
  >
    <div className="mb-3 flex items-center gap-3 px-1">
      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        {label}
      </span>
      <span aria-hidden="true" className="h-px flex-1 bg-[var(--onyx-line)]" />
    </div>
    <div className="relative aspect-square overflow-hidden rounded-onyx border border-[var(--onyx-line)] bg-[var(--onyx-canvas)]">
      {children}
    </div>
    {corners.map((corner) => (
      <span
        key={corner}
        aria-hidden="true"
        className={`pointer-events-none absolute h-2.5 w-2.5 border-[var(--onyx-brass)]/60 ${corner}`}
      />
    ))}
  </div>
);

export default InstrumentFrame;
```

`ProductPlate.jsx`:

```jsx
import InstrumentFrame from "./InstrumentFrame";

const ProductPlate = ({ label, children, caption, showNote = true, className = "" }) => (
  <figure className={className}>
    <InstrumentFrame label={label}>
      <div className="flex h-full w-full items-center justify-center p-4">{children}</div>
    </InstrumentFrame>
    <figcaption className="mt-3 flex flex-wrap items-baseline justify-between gap-2 px-1">
      {caption ? (
        <span className="text-sm text-[var(--onyx-bone)]">{caption}</span>
      ) : (
        <span aria-hidden="true" />
      )}
      {showNote ? (
        <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
          Illustrative product views · sample data
        </span>
      ) : null}
    </figcaption>
  </figure>
);

export default ProductPlate;
```

`index.js`:

```js
export { default as CopyButton, COPY_FAILED_MESSAGE } from "./CopyButton";
export { default as CodeBlock } from "./CodeBlock";
export { default as SectionIntro } from "./SectionIntro";
export { default as InstrumentFrame } from "./InstrumentFrame";
export { default as ProductPlate } from "./ProductPlate";
```

- [ ] **Step 4: Run tests, format/lint, commit**

Run: `npx vitest run src/components/marketing/primitives/primitives.test.jsx`
Expected: PASS. Format/lint the new files, then:

```bash
git add frontend/src/components/marketing/primitives
git commit -m "feat: add marketing copy, code, and instrument primitives"
```

---

### Task 4: Three.js aperture scene, capability gate, generator, and committed stills

**Files:**
- Modify: `frontend/package.json`, `frontend/package-lock.json` (add `three@0.188.0`)
- Create: `frontend/src/components/marketing/aperture/capability.js`
- Create: `frontend/src/components/marketing/aperture/capability.test.js`
- Create: `frontend/src/components/marketing/aperture/apertureScene.js`
- Create: `frontend/src/components/marketing/aperture/ApertureStill.jsx`
- Create: `frontend/src/components/marketing/aperture/ApertureStill.test.jsx`
- Create: `frontend/scripts/aperture-generator.html`
- Create: `frontend/scripts/aperture-generator.js`
- Create: `frontend/scripts/generate-aperture-stills.mjs`
- Create: `frontend/src/assets/marketing/aperture/hero-poster.webp`
- Create: `frontend/src/assets/marketing/aperture/signal.webp`
- Create: `frontend/src/assets/marketing/aperture/scan.webp`
- Create: `frontend/src/assets/marketing/aperture/evidence.webp`
- Create: `frontend/src/assets/marketing/aperture/gate.webp`

**Interfaces:**
- `capability.js` exports `canUseAperture({ width, height, reducedMotion, webgl2 })` and `probeWebGL2(doc = document)`. `canUseAperture` is true only for width ≥ 1024, height ≥ 600, reducedMotion false, webgl2 true.
- `apertureScene.js` exports `createApertureScene({ preserveDrawingBuffer = false, onError } = {})`. The returned controller exposes `mount(container)`, `setState(state, { immediate = false } = {})`, `resize()`, `pause()`, `resume()`, `renderNow()`, `capture()`, and `dispose()`. `capture()` returns a `data:image/webp` URL and is only used by the development generator.
- `ApertureStill.jsx` exports `APERTURE_STILLS` and default `ApertureStill({ stage = "hero", alt, priority = false, className = "" })`. Stage keys are `hero`, `signal`, `scan`, `evidence`, `gate`; each image is 1200×1200 with explicit width/height.
- The live scene is the only module that imports `three`; no other file may import it.

- [ ] **Step 1: Write the failing capability and still tests**

Create `capability.test.js`:

```js
import { describe, expect, it } from "vitest";
import { canUseAperture } from "./capability";

const base = { width: 1440, height: 900, reducedMotion: false, webgl2: true };

describe("aperture capability", () => {
  it("requires the approved desktop viewport, motion preference, and WebGL 2", () => {
    expect(canUseAperture(base)).toBe(true);
    expect(canUseAperture({ ...base, width: 1023 })).toBe(false);
    expect(canUseAperture({ ...base, height: 599 })).toBe(false);
    expect(canUseAperture({ ...base, reducedMotion: true })).toBe(false);
    expect(canUseAperture({ ...base, webgl2: false })).toBe(false);
    expect(canUseAperture({ ...base, width: 1024, height: 600 })).toBe(true);
  });
});
```

Create `ApertureStill.test.jsx`:

```jsx
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import ApertureStill, { APERTURE_STILLS } from "./ApertureStill";

describe("ApertureStill", () => {
  it("renders the committed still for each approved stage with dimensions", () => {
    for (const stage of ["signal", "scan", "evidence", "gate"]) {
      const { unmount } = render(<ApertureStill stage={stage} />);
      const image = screen.getByRole("img", { name: APERTURE_STILLS[stage].alt });
      expect(image).toHaveAttribute("width", "1200");
      expect(image).toHaveAttribute("height", "1200");
      expect(image).toHaveAttribute("loading", "lazy");
      expect(image).toHaveAttribute("decoding", "async");
      unmount();
    }
  });

  it("loads the hero poster eagerly with high fetch priority", () => {
    render(<ApertureStill stage="hero" priority />);
    const image = screen.getByRole("img", { name: APERTURE_STILLS.hero.alt });
    expect(image).toHaveAttribute("loading", "eager");
    expect(image).toHaveAttribute("fetchpriority", "high");
    expect(image).toHaveAttribute("decoding", "sync");
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run from `frontend/`: `npx vitest run src/components/marketing/aperture/capability.test.js src/components/marketing/aperture/ApertureStill.test.jsx`
Expected: FAIL — modules and assets do not exist.

- [ ] **Step 3: Implement `capability.js`**

```js
export const canUseAperture = ({ width, height, reducedMotion, webgl2 }) =>
  width >= 1024 && height >= 600 && !reducedMotion && Boolean(webgl2);

export function probeWebGL2(doc = typeof document === "undefined" ? null : document) {
  if (!doc) return false;
  let canvas;
  try {
    canvas = doc.createElement("canvas");
    const context = canvas.getContext("webgl2");
    if (!context) return false;
    context.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  } finally {
    canvas = null;
  }
}
```

- [ ] **Step 4: Install the only new runtime dependency**

Run from `frontend/`:

```bash
npm install three@0.188.0
```

Expected: `package.json` and `package-lock.json` change; `npm ls three` prints `three@0.188.0`.

- [ ] **Step 5: Implement `apertureScene.js`**

Use the following exact public lifecycle and scene composition. Keep every geometry, material, texture, render target, and renderer disposable.

```js
import * as THREE from "three";

const BG = 0x0b0c0d;
const BRASS = 0xb98b3e;
const GUNMETAL = 0x202426;
const DEFAULT_STATE = {
  stageIndex: 0,
  stage: "signal",
  openness: 0.08,
  focus: 0,
  sweep: 0,
  ringTurns: 0,
  seal: 0,
  codeVisibility: 0,
  nodeIntensity: 0,
  tiltX: 0,
  tiltY: 0,
};

const clamp01 = (value) => Math.min(1, Math.max(0, value));
const lerp = (a, b, amount) => a + (b - a) * amount;

function makeGradientTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(256, 210, 30, 256, 256, 300);
  gradient.addColorStop(0, "#202426");
  gradient.addColorStop(0.55, "#121415");
  gradient.addColorStop(1, "#0b0c0d");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 512, 512);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function makeSignalTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 1024;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#0c0f10";
  ctx.fillRect(0, 0, 1024, 1024);
  ctx.font = "22px monospace";
  ctx.fillStyle = "rgba(168, 165, 156, 0.34)";
  const lines = [
    "const gate = await onyx.gate({",
    "  repository: 'github.com/acme/app',",
    "  base_sha: '4f2c9a1',",
    "  head_sha: '9b8e7d2',",
    "});",
    "",
    "finding scanner='semgrep'",
    "rule='python.lang.security.audit'",
    "file='app/auth.py:42'",
    "cwe='CWE-89' severity='high'",
  ];
  lines.forEach((line, index) => ctx.fillText(line, 90, 170 + index * 66));
  const nodes = [
    { x: 740, y: 230, color: "#d3a747", label: "MEDIUM" },
    { x: 820, y: 520, color: "#d06f66", label: "HIGH" },
    { x: 690, y: 790, color: "#5daf78", label: "LOW" },
  ];
  for (const node of nodes) {
    ctx.beginPath();
    ctx.arc(node.x, node.y, 18, 0, Math.PI * 2);
    ctx.fillStyle = node.color;
    ctx.fill();
    ctx.font = "18px monospace";
    ctx.fillStyle = "rgba(244, 241, 234, 0.7)";
    ctx.fillText(node.label, node.x + 34, node.y + 7);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function makeSerialTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, 512, 128);
  ctx.font = "600 44px monospace";
  ctx.fillStyle = "#d3a747";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("ONYX / 001", 256, 64);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function createBladeGeometry(holeRadius) {
  const shape = new THREE.Shape();
  shape.absarc(0, 0, 1.28, 0, Math.PI * 2, false);
  const hole = new THREE.Path();
  for (let index = 0; index < 9; index += 1) {
    const angle = (index / 9) * Math.PI * 2 + Math.PI / 9;
    const x = Math.cos(angle) * holeRadius;
    const y = Math.sin(angle) * holeRadius;
    if (index === 0) hole.moveTo(x, y);
    else hole.lineTo(x, y);
  }
  hole.closePath();
  shape.holes.push(hole);
  return new THREE.ShapeGeometry(shape, 64);
}

function createBladeEdge(holeRadius) {
  const points = [];
  for (let index = 0; index < 9; index += 1) {
    const angle = (index / 9) * Math.PI * 2 + Math.PI / 9;
    points.push(new THREE.Vector3(Math.cos(angle) * holeRadius, Math.sin(angle) * holeRadius, 0.21));
  }
  points.push(points[0].clone());
  return new THREE.BufferGeometry().setFromPoints(points);
}

export function createApertureScene({ preserveDrawingBuffer = false, onError } = {}) {
  let renderer = null;
  let scene = null;
  let camera = null;
  let container = null;
  let assembly = null;
  let ringGroup = null;
  let bladeMesh = null;
  let bladeEdge = null;
  let bladeMaterial = null;
  let edgeMaterial = null;
  let signalMaterial = null;
  let glassMaterial = null;
  let backgroundTexture = null;
  let signalTexture = null;
  let serialTexture = null;
  let environmentTexture = null;
  let frameId = null;
  let paused = false;
  let disposed = false;
  let failed = false;
  const current = { ...DEFAULT_STATE };
  const target = { ...DEFAULT_STATE };
  const disposables = [];

  const disposeObject = (object) => {
    object?.geometry?.dispose?.();
    const materials = Array.isArray(object?.material) ? object.material : [object?.material];
    materials.filter(Boolean).forEach((material) => {
      Object.values(material).forEach((value) => {
        if (value?.isTexture) value.dispose();
      });
      material.dispose?.();
    });
  };

  const fail = (error) => {
    if (failed) return;
    failed = true;
    onError?.(error);
  };

  const updateVisual = (state) => {
    if (!bladeMesh || !bladeEdge) return;
    const holeRadius = 0.24 + clamp01(state.openness) * 0.82;
    bladeMesh.geometry.dispose();
    bladeMesh.geometry = createBladeGeometry(holeRadius);
    bladeEdge.geometry.dispose();
    bladeEdge.geometry = createBladeEdge(holeRadius);
    if (signalMaterial) signalMaterial.opacity = 0.22 + clamp01(state.codeVisibility) * 0.78;
    if (glassMaterial) glassMaterial.opacity = 0.08 + clamp01(state.focus) * 0.08;
    if (ringGroup) ringGroup.rotation.z = -state.ringTurns * Math.PI * 2;
    if (assembly) {
      assembly.rotation.x = -0.08 + state.tiltX * 0.035;
      assembly.rotation.y = -0.24 + state.sweep * 0.06 + state.tiltY * 0.035;
      assembly.rotation.z = state.seal * 0.018;
    }
  };

  const tick = () => {
    frameId = null;
    if (paused || disposed) return;
    const keys = ["openness", "focus", "sweep", "ringTurns", "seal", "codeVisibility", "nodeIntensity", "tiltX", "tiltY"];
    let moving = false;
    for (const key of keys) {
      const next = lerp(current[key], target[key], 0.14);
      if (Math.abs(next - target[key]) > 0.0005) moving = true;
      current[key] = next;
    }
    current.stageIndex = target.stageIndex;
    current.stage = target.stage;
    updateVisual(current);
    renderer?.render(scene, camera);
    if (moving) frameId = requestAnimationFrame(tick);
  };

  const requestRender = () => {
    if (paused || disposed || frameId !== null) return;
    frameId = requestAnimationFrame(tick);
  };

  const resize = () => {
    if (!renderer || !container) return;
    const width = Math.max(1, container.clientWidth || 1);
    const height = Math.max(1, container.clientHeight || width);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  };

  const mount = (node) => {
    if (disposed) throw new Error("Aperture scene is disposed");
    container = node;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
        preserveDrawingBuffer,
      });
      renderer.setClearColor(BG, 1);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.domElement.style.display = "block";
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      container.appendChild(renderer.domElement);
      renderer.domElement.addEventListener("webglcontextlost", (event) => {
        event.preventDefault();
        fail(new Error("WebGL context lost"));
      });

      scene = new THREE.Scene();
      scene.background = new THREE.Color(BG);
      scene.fog = new THREE.Fog(BG, 7, 14);
      camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
      camera.position.set(0, 0.15, 5.7);
      camera.lookAt(0, 0, 0);

      backgroundTexture = makeGradientTexture();
      const background = new THREE.Mesh(
        new THREE.PlaneGeometry(10, 10),
        new THREE.MeshBasicMaterial({ map: backgroundTexture, depthWrite: false })
      );
      background.position.z = -1.6;
      scene.add(background);

      assembly = new THREE.Group();
      scene.add(assembly);

      const barrel = new THREE.Mesh(
        new THREE.CylinderGeometry(1.78, 1.9, 0.56, 128, 1, true),
        new THREE.MeshStandardMaterial({
          color: 0x141618,
          metalness: 0.88,
          roughness: 0.36,
          envMapIntensity: 1.1,
        })
      );
      barrel.rotation.x = Math.PI / 2;
      assembly.add(barrel);

      ringGroup = new THREE.Group();
      ringGroup.position.z = 0.3;
      assembly.add(ringGroup);

      const brassRing = new THREE.Mesh(
        new THREE.TorusGeometry(1.58, 0.11, 24, 160),
        new THREE.MeshStandardMaterial({
          color: BRASS,
          metalness: 0.92,
          roughness: 0.28,
          envMapIntensity: 1.3,
        })
      );
      ringGroup.add(brassRing);

      const innerRing = new THREE.Mesh(
        new THREE.TorusGeometry(1.3, 0.055, 20, 160),
        new THREE.MeshStandardMaterial({ color: 0x3a3d3f, metalness: 0.8, roughness: 0.32 })
      );
      innerRing.position.z = 0.06;
      assembly.add(innerRing);

      const tickGeometry = new THREE.BoxGeometry(0.014, 0.1, 0.02);
      const tickMaterial = new THREE.MeshStandardMaterial({ color: 0xd9c79c, metalness: 0.6, roughness: 0.4 });
      for (let index = 0; index < 24; index += 1) {
        const angle = (index / 24) * Math.PI * 2;
        const long = index % 6 === 0;
        const tick = new THREE.Mesh(tickGeometry, tickMaterial);
        tick.position.set(Math.cos(angle) * 1.58, Math.sin(angle) * 1.58, 0.39);
        tick.rotation.z = -angle;
        tick.scale.y = long ? 1.35 : 0.65;
        ringGroup.add(tick);
      }

      bladeMaterial = new THREE.MeshStandardMaterial({
        color: GUNMETAL,
        metalness: 0.78,
        roughness: 0.34,
        side: THREE.DoubleSide,
      });
      bladeMesh = new THREE.Mesh(createBladeGeometry(0.24), bladeMaterial);
      bladeMesh.position.z = 0.2;
      assembly.add(bladeMesh);

      edgeMaterial = new THREE.LineBasicMaterial({ color: BRASS, transparent: true, opacity: 0.7 });
      bladeEdge = new THREE.Line(createBladeEdge(0.24), edgeMaterial);
      assembly.add(bladeEdge);

      signalTexture = makeSignalTexture();
      signalMaterial = new THREE.MeshBasicMaterial({
        map: signalTexture,
        transparent: true,
        opacity: 0.22,
        depthWrite: false,
      });
      const signalPlane = new THREE.Mesh(new THREE.PlaneGeometry(2.25, 2.25), signalMaterial);
      signalPlane.position.z = -0.16;
      assembly.add(signalPlane);

      glassMaterial = new THREE.MeshPhysicalMaterial({
        color: 0xffffff,
        metalness: 0,
        roughness: 0.06,
        transparent: true,
        opacity: 0.12,
        clearcoat: 1,
        clearcoatRoughness: 0.08,
        envMapIntensity: 1.4,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      const glass = new THREE.Mesh(
        new THREE.SphereGeometry(1.31, 64, 32, 0, Math.PI * 2, 0, Math.PI / 2),
        glassMaterial
      );
      glass.rotation.x = Math.PI / 2;
      glass.position.z = 0.14;
      assembly.add(glass);

      serialTexture = makeSerialTexture();
      const serial = new THREE.Mesh(
        new THREE.PlaneGeometry(0.74, 0.185),
        new THREE.MeshBasicMaterial({ map: serialTexture, transparent: true, depthWrite: false })
      );
      serial.position.set(0, -1.48, 0.45);
      assembly.add(serial);

      scene.add(new THREE.AmbientLight(0xffffff, 0.34));
      const key = new THREE.DirectionalLight(0xffd6a0, 3.1);
      key.position.set(-3.5, 4.2, 5);
      scene.add(key);
      const rim = new THREE.DirectionalLight(0xd3a747, 2.2);
      rim.position.set(4, 1.4, 2.4);
      scene.add(rim);
      const fill = new THREE.PointLight(0x719fb4, 0.7, 12);
      fill.position.set(-2.4, -2.4, 3);
      scene.add(fill);

      const environmentScene = new THREE.Scene();
      environmentScene.background = new THREE.Color(BG);
      const envGeometry = new THREE.PlaneGeometry(6, 6);
      const warm = new THREE.Mesh(envGeometry, new THREE.MeshBasicMaterial({ color: 0xffd6a0 }));
      warm.position.set(-4, 4, -3);
      environmentScene.add(warm);
      const cool = new THREE.Mesh(envGeometry, new THREE.MeshBasicMaterial({ color: 0x5b7f92 }));
      cool.position.set(4, -2, -2);
      environmentScene.add(cool);
      const pmrem = new THREE.PMREMGenerator(renderer);
      environmentTexture = pmrem.fromScene(environmentScene, 0.04).texture;
      scene.environment = environmentTexture;
      pmrem.dispose();
      disposeObject(warm);
      disposeObject(cool);
      envGeometry.dispose();

      updateVisual(current);
      resize();
      requestRender();
    } catch (error) {
      fail(error);
    }
  };

  const setState = (state = {}, { immediate = false } = {}) => {
    Object.assign(target, DEFAULT_STATE, state);
    if (immediate) Object.assign(current, target);
    updateVisual(current);
    requestRender();
  };

  const pause = () => {
    paused = true;
    if (frameId !== null) cancelAnimationFrame(frameId);
    frameId = null;
  };

  const resume = () => {
    if (paused) paused = false;
    requestRender();
  };

  const renderNow = () => {
    if (renderer && scene && camera) {
      updateVisual(current);
      renderer.render(scene, camera);
    }
  };

  const capture = () => {
    renderNow();
    return renderer?.domElement?.toDataURL("image/webp", 0.9) ?? "";
  };

  const dispose = () => {
    if (disposed) return;
    disposed = true;
    pause();
    scene?.traverse(disposeObject);
    [backgroundTexture, signalTexture, serialTexture, environmentTexture].forEach((texture) =>
      texture?.dispose?.()
    );
    renderer?.dispose();
    renderer?.domElement?.remove?.();
    renderer = null;
    scene = null;
    camera = null;
    container = null;
    assembly = null;
    ringGroup = null;
    bladeMesh = null;
    bladeEdge = null;
    bladeMaterial = null;
    edgeMaterial = null;
    signalMaterial = null;
    glassMaterial = null;
    disposables.length = 0;
  };

  return { mount, setState, resize, pause, resume, renderNow, capture, dispose };
}
```

The scene must remain procedural: no remote HDRIs, no postprocessing, no second renderer. Keep the nine-sided blade hole, brass tick ring, signal plane, and serial plaque.

- [ ] **Step 6: Create the development generator and committed stills**

`frontend/scripts/aperture-generator.html`:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <title>ONYX aperture still generator</title>
  </head>
  <body style="margin: 0; background: #0b0c0d">
    <div id="stage" style="width: 1200px; height: 1200px"></div>
    <script type="module" src="/scripts/aperture-generator.js"></script>
  </body>
</html>
```

`frontend/scripts/aperture-generator.js`:

```js
import { createApertureScene } from "/src/components/marketing/aperture/apertureScene.js";

const stage = document.getElementById("stage");
const scene = createApertureScene({ preserveDrawingBuffer: true });
scene.mount(stage);
scene.resize();

const evidence = {
  stageIndex: 2,
  stage: "evidence",
  openness: 0.9,
  focus: 1,
  sweep: 1,
  ringTurns: 0.5,
  seal: 0,
  codeVisibility: 1,
  nodeIntensity: 1,
};

window.__renderAperture = (state) => {
  scene.setState({ ...evidence, ...state }, { immediate: true });
  return scene.capture();
};

window.__apertureReady = true;
```

`frontend/scripts/generate-aperture-stills.mjs`:

```js
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright";
import { createServer } from "vite";

const root = resolve(import.meta.dirname, "..");
const output = resolve(root, "src/assets/marketing/aperture");
const jobs = [
  ["hero-poster.webp", {}],
  ["signal.webp", { stageIndex: 0, stage: "signal", openness: 0.08, focus: 0, sweep: 0, ringTurns: 0, seal: 0, codeVisibility: 0, nodeIntensity: 0 }],
  ["scan.webp", { stageIndex: 1, stage: "scan", openness: 0.65, focus: 0.5, sweep: 1, ringTurns: 0.25, seal: 0, codeVisibility: 0.7, nodeIntensity: 0.7 }],
  ["evidence.webp", {}],
  ["gate.webp", { stageIndex: 3, stage: "gate", openness: 0.45, focus: 1, sweep: 1, ringTurns: 0.75, seal: 1, codeVisibility: 0.45, nodeIntensity: 0.45 }],
];

mkdirSync(output, { recursive: true });
const server = await createServer({
  root,
  logLevel: "error",
  server: { port: 4317, strictPort: true },
});
await server.listen();
const browser = await chromium.launch({
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 1200 }, deviceScaleFactor: 1 });
  await page.goto("http://127.0.0.1:4317/scripts/aperture-generator.html", { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.__apertureReady === true, null, { timeout: 30000 });
  for (const [file, state] of jobs) {
    const dataUrl = await page.evaluate((nextState) => window.__renderAperture(nextState), state);
    if (!dataUrl.startsWith("data:image/webp;base64,")) throw new Error(`No WebP produced for ${file}`);
    const buffer = Buffer.from(dataUrl.split(",")[1], "base64");
    const limit = file === "hero-poster.webp" ? 120 * 1024 : 110 * 1024;
    if (buffer.length > limit) throw new Error(`${file} is ${buffer.length} bytes; budget is ${limit}`);
    writeFileSync(resolve(output, file), buffer);
    console.log(`${file}: ${buffer.length} bytes`);
  }
} finally {
  await browser.close();
  await server.close();
}
```

Run from `frontend/`: `node scripts/generate-aperture-stills.mjs`
Expected: five WebP files under `frontend/src/assets/marketing/aperture/`, each within budget. If the generator cannot launch WebGL in headless Chromium, run `npx playwright install chromium`, then retry; do not replace the stills with placeholder art.

- [ ] **Step 7: Implement `ApertureStill.jsx`**

```jsx
import heroPoster from "../../../assets/marketing/aperture/hero-poster.webp";
import signalStill from "../../../assets/marketing/aperture/signal.webp";
import scanStill from "../../../assets/marketing/aperture/scan.webp";
import evidenceStill from "../../../assets/marketing/aperture/evidence.webp";
import gateStill from "../../../assets/marketing/aperture/gate.webp";

export const APERTURE_STILLS = {
  hero: {
    src: heroPoster,
    alt: "Illustrative ONYX aperture lens open over a dark evidence plane, with the brass calibration ring and three severity nodes.",
  },
  signal: {
    src: signalStill,
    alt: "Illustrative aperture lens closed to a narrow opening in the Signal state.",
  },
  scan: {
    src: scanStill,
    alt: "Illustrative aperture lens opening across scanner rows in the Scan state.",
  },
  evidence: {
    src: evidenceStill,
    alt: "Illustrative aperture lens fully open over code lines and severity nodes in the Evidence state.",
  },
  gate: {
    src: gateStill,
    alt: "Illustrative aperture lens stopped down with a sealed brass ring in the Gate state.",
  },
};

const ApertureStill = ({ stage = "hero", alt, priority = false, className = "" }) => {
  const still = APERTURE_STILLS[stage] ?? APERTURE_STILLS.hero;
  return (
    <img
      src={still.src}
      alt={alt ?? still.alt}
      width={1200}
      height={1200}
      loading={priority ? "eager" : "lazy"}
      fetchPriority={priority ? "high" : "auto"}
      decoding={priority ? "sync" : "async"}
      draggable={false}
      className={`h-full w-full object-cover ${className}`}
    />
  );
};

export default ApertureStill;
```

- [ ] **Step 8: Run targeted tests, verify asset budgets, format, and commit**

Run from `frontend/`:

```bash
npx vitest run src/components/marketing/aperture/capability.test.js src/components/marketing/aperture/ApertureStill.test.jsx
node -e "const fs=require('fs');const p='src/assets/marketing/aperture';let t=0;for(const f of fs.readdirSync(p)){const n=fs.statSync(p+'/'+f).size;t+=n;console.log(f,n)}console.log('TOTAL',t)"
npx prettier --write src/components/marketing/aperture/capability.js src/components/marketing/aperture/capability.test.js src/components/marketing/aperture/apertureScene.js src/components/marketing/aperture/ApertureStill.jsx src/components/marketing/aperture/ApertureStill.test.jsx scripts/aperture-generator.js scripts/generate-aperture-stills.mjs
npx eslint src/components/marketing/aperture/capability.js src/components/marketing/aperture/capability.test.js src/components/marketing/aperture/apertureScene.js src/components/marketing/aperture/ApertureStill.jsx src/components/marketing/aperture/ApertureStill.test.jsx
```

Expected: tests PASS, hero poster ≤ 120 KB, each stage still ≤ 110 KB, total ≤ 560 KB, lint clean. Then commit:

```bash
git add frontend/package.json frontend/package-lock.json frontend/scripts frontend/src/assets/marketing/aperture frontend/src/components/marketing/aperture/capability.js frontend/src/components/marketing/aperture/capability.test.js frontend/src/components/marketing/aperture/apertureScene.js frontend/src/components/marketing/aperture/ApertureStill.jsx frontend/src/components/marketing/aperture/ApertureStill.test.jsx
git commit -m "feat: add procedural aperture scene and committed stills"
```

---

### Task 5: ApertureCanvas lifecycle, lazy loading gate, and still fallback

**Files:**
- Create: `frontend/src/components/marketing/aperture/ApertureCanvas.jsx`
- Create: `frontend/src/components/marketing/aperture/ApertureCanvas.test.jsx`
- Modify: `frontend/src/test-setup.js` (add a default `matchMedia` stub for jsdom)

**Interfaces:**
- `ApertureCanvas({ stage = "signal", stateRef, sceneApiRef, className = "", loadScene = () => import("./apertureScene"), probe = probeWebGL2 })`.
- The component renders `ApertureStill` whenever it is not live. It never requests `loadScene` on mobile, short viewports, reduced motion, or failed WebGL 2.
- On success it calls `scene.mount(container)`, assigns the controller to `sceneApiRef.current`, seeds `scene.setState(stateRef.current, { immediate: true })`, and calls `scene.resize()`.
- On import, construction, or context-loss failure it calls `scene.dispose()` once, logs one non-secret `console.warn`, and permanently shows the still. It never retries the import.
- Offscreen or hidden documents call `scene.pause()`; returning calls `scene.resume()`. Unmount always disposes.

- [ ] **Step 1: Add the jsdom media-query stub**

Append to `frontend/src/test-setup.js`:

```js
if (!window.matchMedia) {
  window.matchMedia = (query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() {
      return false;
    },
  });
}
```

- [ ] **Step 2: Write the failing lifecycle tests**

Create `ApertureCanvas.test.jsx`:

```jsx
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import ApertureCanvas from "./ApertureCanvas";

const setViewport = (width, height) => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
};

const setMatchMedia = (matches) => {
  window.matchMedia = vi.fn((query) => ({
    matches,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
};

const installImmediateObserver = () => {
  class Observer {
    constructor(callback) {
      this.callback = callback;
    }
    observe() {
      this.callback([{ isIntersecting: true }]);
    }
    disconnect() {}
    unobserve() {}
    takeRecords() {
      return [];
    }
  }
  global.IntersectionObserver = Observer;
  window.IntersectionObserver = Observer;
};

const installIdle = () => {
  window.requestIdleCallback = (callback) => {
    callback({ didTimeout: false, timeRemaining: () => 10 });
    return 1;
  };
  window.cancelIdleCallback = vi.fn();
};

let warnSpy;

beforeEach(() => {
  setViewport(1440, 900);
  setMatchMedia(false);
  installImmediateObserver();
  installIdle();
  warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
  warnSpy.mockRestore();
  vi.restoreAllMocks();
  delete window.requestIdleCallback;
  delete window.cancelIdleCallback;
});

describe("ApertureCanvas", () => {
  it("never requests the scene when motion is reduced", () => {
    setMatchMedia(true);
    const loadScene = vi.fn();
    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    expect(loadScene).not.toHaveBeenCalled();
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("never requests the scene on a small viewport or failed WebGL 2 probe", () => {
    setViewport(390, 844);
    const small = vi.fn();
    const first = render(<ApertureCanvas loadScene={small} probe={() => true} />);
    expect(small).not.toHaveBeenCalled();
    first.unmount();

    setViewport(1440, 900);
    const noWebgl = vi.fn();
    render(<ApertureCanvas loadScene={noWebgl} probe={() => false} />);
    expect(noWebgl).not.toHaveBeenCalled();
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("renders the still and does not retry when the lazy import rejects", async () => {
    const loadScene = vi.fn().mockRejectedValue(new Error("chunk blocked"));
    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    await waitFor(() => expect(loadScene).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(warnSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(loadScene).toHaveBeenCalledTimes(1);
  });

  it("mounts once, seeds state, and disposes on unmount", async () => {
    const fakeScene = {
      mount: vi.fn(),
      setState: vi.fn(),
      resize: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      dispose: vi.fn(),
    };
    const loadScene = vi.fn().mockResolvedValue({
      createApertureScene: () => fakeScene,
    });
    const stateRef = { current: { stage: "scan", stageIndex: 1 } };
    const sceneApiRef = { current: null };
    const { unmount } = render(
      <ApertureCanvas loadScene={loadScene} probe={() => true} stateRef={stateRef} sceneApiRef={sceneApiRef} />
    );
    await waitFor(() => expect(fakeScene.mount).toHaveBeenCalledTimes(1));
    expect(sceneApiRef.current).toBe(fakeScene);
    expect(fakeScene.setState).toHaveBeenCalledWith(stateRef.current, { immediate: true });
    expect(fakeScene.resize).toHaveBeenCalled();
    unmount();
    expect(fakeScene.dispose).toHaveBeenCalledTimes(1);
  });
});
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `npx vitest run src/components/marketing/aperture/ApertureCanvas.test.jsx`
Expected: FAIL — component missing.

- [ ] **Step 4: Implement `ApertureCanvas.jsx`**

```jsx
import { useCallback, useEffect, useRef, useState } from "react";
import ApertureStill from "./ApertureStill";
import { canUseAperture, probeWebGL2 } from "./capability";
import { getApertureState } from "./apertureState";

const loadApertureScene = () => import("./apertureScene");

const ApertureCanvas = ({
  stage = "signal",
  stateRef,
  sceneApiRef,
  className = "",
  loadScene = loadApertureScene,
  probe = probeWebGL2,
}) => {
  const containerRef = useRef(null);
  const sceneRef = useRef(null);
  const loadingRef = useRef(false);
  const failedRef = useRef(false);
  const mountedRef = useRef(true);
  const [mode, setMode] = useState("still");
  const [eligible, setEligible] = useState(false);
  const [visible, setVisible] = useState(false);
  const [documentVisible, setDocumentVisible] = useState(true);

  const releaseScene = useCallback(() => {
    sceneRef.current?.dispose?.();
    sceneRef.current = null;
    if (sceneApiRef) sceneApiRef.current = null;
  }, [sceneApiRef]);

  const fail = useCallback(() => {
    failedRef.current = true;
    releaseScene();
    if (mountedRef.current) setMode("failed");
  }, [releaseScene]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      releaseScene();
    };
  }, [releaseScene]);

  useEffect(() => {
    const update = () => {
      const reduced =
        window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      const base = canUseAperture({
        width: window.innerWidth,
        height: window.innerHeight,
        reducedMotion: reduced,
        webgl2: true,
      });
      setEligible(base && Boolean(probe()));
    };
    update();
    window.addEventListener("resize", update);
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    query?.addEventListener?.("change", update);
    return () => {
      window.removeEventListener("resize", update);
      query?.removeEventListener?.("change", update);
    };
  }, [probe]);

  useEffect(() => {
    if (!eligible) {
      releaseScene();
      if (mountedRef.current) setMode("still");
      return undefined;
    }
    const node = containerRef.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return undefined;
    }
    const observer = new IntersectionObserver(
      ([entry]) => setVisible(Boolean(entry?.isIntersecting)),
      { rootMargin: "100% 0px" }
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [eligible, releaseScene]);

  useEffect(() => {
    const onVisibility = () => setDocumentVisible(document.visibilityState !== "hidden");
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, []);

  useEffect(() => {
    if (!eligible || !visible || sceneRef.current || loadingRef.current || failedRef.current) {
      return undefined;
    }
    let cancelled = false;
    loadingRef.current = true;
    setMode("loading");

    const start = async () => {
      try {
        const module = await loadScene();
        if (cancelled || !mountedRef.current) return;
        const scene = module.createApertureScene({ onError: fail });
        scene.mount(containerRef.current);
        if (cancelled || !mountedRef.current) {
          scene.dispose();
          return;
        }
        sceneRef.current = scene;
        if (sceneApiRef) sceneApiRef.current = scene;
        scene.setState(stateRef?.current ?? getApertureState(0), { immediate: true });
        scene.resize();
        setMode("live");
      } catch (error) {
        if (!cancelled) {
          console.warn(
            "ONYX aperture scene unavailable; using committed stills.",
            error?.message ?? error
          );
          fail();
        }
      } finally {
        loadingRef.current = false;
      }
    };

    const idle = window.requestIdleCallback
      ? window.requestIdleCallback(start, { timeout: 1200 })
      : window.setTimeout(start, 200);

    return () => {
      cancelled = true;
      if (window.cancelIdleCallback && typeof idle === "number") {
        window.cancelIdleCallback(idle);
      } else {
        window.clearTimeout(idle);
      }
    };
  }, [eligible, visible, loadScene, stateRef, sceneApiRef, fail]);

  useEffect(() => {
    if (mode !== "live" || !sceneRef.current) return;
    if (visible && documentVisible) sceneRef.current.resume();
    else sceneRef.current.pause();
  }, [mode, visible, documentVisible]);

  useEffect(() => {
    if (mode === "live") sceneRef.current?.resize();
  }, [mode]);

  return (
    <div className={`relative h-full w-full ${className}`}>
      <div
        ref={containerRef}
        aria-hidden="true"
        data-testid="aperture-live"
        className={`absolute inset-0 transition-opacity duration-300 ${
          mode === "live" ? "opacity-100" : "opacity-0"
        }`}
      />
      {mode !== "live" ? (
        <ApertureStill stage={stage} className="absolute inset-0" />
      ) : null}
    </div>
  );
};

export default ApertureCanvas;
```

The load effect must not depend on `mode`; the `loadingRef` prevents a duplicate import when the component re-renders after `setMode("loading")`. This is intentional and avoids cancelling the scheduled idle callback.

- [ ] **Step 5: Run the tests, format, and commit**

Run: `npx vitest run src/components/marketing/aperture/ApertureCanvas.test.jsx`
Expected: PASS. Format/lint the component, test, and setup file, then:

```bash
git add frontend/src/test-setup.js frontend/src/components/marketing/aperture/ApertureCanvas.jsx frontend/src/components/marketing/aperture/ApertureCanvas.test.jsx
git commit -m "feat: gate the aperture canvas behind desktop capabilities"
```

---

### Task 6: Restyled navigation and hero

**Files:**
- Replace: `frontend/src/components/marketing/sections/LandingNavbar.jsx`
- Create: `frontend/src/components/marketing/sections/LandingNavbar.test.jsx`
- Create: `frontend/src/components/marketing/sections/LandingHero.jsx`
- Create: `frontend/src/components/marketing/sections/LandingHero.test.jsx`

**Interfaces:**
- `LandingNavbar()` owns `scrolled` and `open` state; it takes no props. It exposes a mobile panel with `role="group"` and `aria-label="Mobile navigation"`, closes on link selection and `Escape`, and restores focus to the trigger.
- `LandingHero()` uses `HERO_COMMAND`, `heroFacts`, `CopyButton`, `InstrumentFrame`, and `ApertureStill`; the H1 is exactly “Nothing ships *unseen*.” and the poster uses `priority`.

- [ ] **Step 1: Write the failing navbar and hero tests**

Create `LandingNavbar.test.jsx`:

```jsx
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingNavbar from "./LandingNavbar";

const renderNavbar = () =>
  render(
    <MemoryRouter>
      <LandingNavbar />
    </MemoryRouter>
  );

describe("LandingNavbar", () => {
  it("opens the mobile panel and closes it on Escape with focus restored", () => {
    renderNavbar();
    const trigger = screen.getByRole("button", { name: "Open navigation menu" });
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("group", { name: "Mobile navigation" })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger).toHaveFocus();
  });

  it("closes the panel and scrolls when a section link is selected", () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    document.body.innerHTML = '<div id="product"></div>';
    renderNavbar();
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    const panel = screen.getByRole("group", { name: "Mobile navigation" });
    fireEvent.click(within(panel).getByRole("link", { name: "Product" }));
    expect(scrollIntoView).toHaveBeenCalled();
    expect(screen.queryByRole("group", { name: "Mobile navigation" })).not.toBeInTheDocument();
  });

  it("keeps the required desktop destinations and actions", () => {
    renderNavbar();
    for (const name of ["The Lens", "Product", "Field Manual", "Coverage", "Docs"]) {
      expect(screen.getAllByRole("link", { name }).length).toBeGreaterThan(0);
    }
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: "Create account" })[0]).toHaveAttribute(
      "href",
      "/register"
    );
  });
});
```

Create `LandingHero.test.jsx`:

```jsx
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingHero from "./LandingHero";

afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: undefined });
});

describe("LandingHero", () => {
  it("states the promise, command, and four static product facts", () => {
    render(
      <MemoryRouter>
        <LandingHero />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Nothing ships unseen.");
    expect(screen.getByText("python -m cli.onyx scan --path .")).toBeInTheDocument();
    expect(screen.getByText("From backend/ · no API token")).toBeInTheDocument();
    for (const fact of [
      "14 scanner integrations",
      "gate-v1 · changed files only",
      "SARIF 2.1.0 export",
      "Self-hostable",
    ]) {
      expect(screen.getByText(fact)).toBeInTheDocument();
    }
    expect(screen.getByRole("img", { name: /aperture lens/i })).toHaveAttribute(
      "fetchpriority",
      "high"
    );
  });

  it("copies only the fixed local scan command and links the primary action", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(
      <MemoryRouter>
        <LandingHero />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy hero scan command" }));
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute(
      "href",
      "/register"
    );
    expect(screen.getByRole("button", { name: "Run ONYX locally" })).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `npx vitest run src/components/marketing/sections/LandingNavbar.test.jsx src/components/marketing/sections/LandingHero.test.jsx`
Expected: FAIL — new component missing and navbar API differs.

- [ ] **Step 3: Implement `LandingNavbar.jsx`**

```jsx
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { OnyxLockup } from "../../common";

const sectionLinks = [
  { label: "The Lens", id: "lens" },
  { label: "Product", id: "product" },
  { label: "Field Manual", id: "field-manual" },
  { label: "Coverage", id: "coverage" },
];

const LandingNavbar = () => {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const triggerRef = useRef(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const scrollTo = (id) => {
    setOpen(false);
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    document.getElementById(id)?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  const sectionLink = (item, className) => (
    <a
      key={item.id}
      href={`#${item.id}`}
      onClick={(event) => {
        event.preventDefault();
        scrollTo(item.id);
      }}
      className={className}
    >
      {item.label}
    </a>
  );

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-200 ${
        scrolled
          ? "border-b border-[var(--onyx-line)] bg-[#0b0c0d]/95"
          : "border-b border-transparent bg-transparent"
      }`}
    >
      <div className="mx-auto flex h-[72px] max-w-[1320px] items-center justify-between px-6">
        <Link
          to="/"
          aria-label="ONYX home"
          className="inline-flex min-h-[44px] items-center text-[var(--onyx-bone)]"
        >
          <OnyxLockup size={40} tagline={false} />
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-7 md:flex">
          {sectionLinks.map((item) =>
            sectionLink(
              item,
              "inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
            )
          )}
          <Link
            to="/documentation"
            className="inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
          >
            Docs
          </Link>
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          <Link
            to="/login"
            className="inline-flex min-h-[44px] items-center px-3 text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
          >
            Sign in
          </Link>
          <Link
            to="/register"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-onyx bg-[var(--onyx-bone)] px-4 text-[13px] font-semibold text-[var(--onyx-canvas)] transition-colors hover:bg-white"
          >
            Create account
            <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
          </Link>
        </div>

        <button
          ref={triggerRef}
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={open}
          aria-controls="landing-mobile-menu"
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] text-[var(--onyx-bone)] md:hidden"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor">
            {open ? (
              <path strokeLinecap="round" strokeWidth="1.75" d="M6 18 18 6M6 6l12 12" />
            ) : (
              <path strokeLinecap="round" strokeWidth="1.75" d="M4 6h16M4 12h16M4 18h16" />
            )}
          </svg>
        </button>
      </div>

      <AnimatePresence>
        {open ? (
          <motion.div
            id="landing-mobile-menu"
            role="group"
            aria-label="Mobile navigation"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="max-h-[calc(100vh-72px)] overflow-y-auto border-t border-[var(--onyx-line)] bg-[var(--onyx-canvas)] md:hidden"
          >
            <div className="mx-auto flex max-w-[1320px] flex-col px-6 py-4">
              {sectionLinks.map((item) =>
                sectionLink(
                  item,
                  "inline-flex min-h-[44px] items-center border-b border-[var(--onyx-line)] text-sm text-[var(--onyx-fog)]"
                )
              )}
              <Link
                to="/documentation"
                onClick={() => setOpen(false)}
                className="inline-flex min-h-[44px] items-center border-b border-[var(--onyx-line)] text-sm text-[var(--onyx-fog)]"
              >
                Docs
              </Link>
              <div className="mt-4 grid grid-cols-2 gap-3">
                <Link
                  to="/login"
                  onClick={() => setOpen(false)}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] text-sm text-[var(--onyx-bone)]"
                >
                  Sign in
                </Link>
                <Link
                  to="/register"
                  onClick={() => setOpen(false)}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-onyx bg-[var(--onyx-bone)] text-sm font-semibold text-[var(--onyx-canvas)]"
                >
                  Create account
                </Link>
              </div>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </header>
  );
};

export default LandingNavbar;
```

- [ ] **Step 4: Implement `LandingHero.jsx`**

```jsx
import { Link } from "react-router-dom";
import { ArrowDownIcon, ArrowRightIcon } from "@heroicons/react/24/outline";
import { HERO_COMMAND, heroFacts } from "../landingContent";
import { CopyButton, InstrumentFrame } from "../primitives";
import ApertureStill from "../aperture/ApertureStill";

const LandingHero = () => {
  const scrollToFieldManual = () => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    document.getElementById("field-manual")?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  return (
    <section id="top" className="relative border-b border-[var(--onyx-line)] pt-28 pb-16 md:pt-36">
      <div className="mx-auto max-w-[1320px] px-6">
        <div className="grid gap-14 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
              ONYX / Security intelligence
            </p>
            <h1 className="mt-6 max-w-[11ch] font-display text-[clamp(3.25rem,7.5vw,7.25rem)] leading-[0.92] tracking-tight text-[var(--onyx-bone)]">
              Nothing ships <em className="text-[var(--onyx-brass)]">unseen</em>.
            </h1>
            <p className="mt-7 max-w-[58ch] text-base leading-relaxed text-[var(--onyx-fog)] md:text-lg">
              ONYX scans your source, proves every finding with its evidence, and gates the pull
              request before it merges.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link
                to="/register"
                className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-onyx bg-[var(--onyx-bone)] px-5 text-sm font-semibold text-[var(--onyx-canvas)] transition-colors hover:bg-white"
              >
                Create account
                <ArrowRightIcon aria-hidden="true" className="h-4 w-4" />
              </Link>
              <button
                type="button"
                onClick={scrollToFieldManual}
                className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] px-5 text-sm font-medium text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
              >
                Run ONYX locally
              </button>
            </div>

            <div className="mt-8 max-w-xl rounded-panel border border-[var(--onyx-line-strong)] bg-[var(--onyx-surface)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <code className="font-mono text-[12px] text-[var(--onyx-bone)]">{HERO_COMMAND}</code>
                <CopyButton text={HERO_COMMAND} label="hero scan command" />
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--onyx-line)] pt-3">
                <p className="text-xs text-[var(--onyx-fog)]">From backend/ · no API token</p>
                <button
                  type="button"
                  onClick={scrollToFieldManual}
                  className="inline-flex min-h-[44px] items-center gap-2 text-xs font-medium text-[var(--onyx-brass)]"
                >
                  How it runs <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <ul className="mt-9 grid grid-cols-2 gap-px overflow-hidden border-y border-[var(--onyx-line)] bg-[var(--onyx-line)] sm:grid-cols-4">
              {heroFacts.map((fact) => (
                <li key={fact} className="bg-[var(--onyx-canvas)] px-3 py-4 font-mono text-[10px] uppercase leading-relaxed tracking-[0.1em] text-[var(--onyx-fog)]">
                  {fact}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <InstrumentFrame label="ONYX / APERTURE / 001">
              <ApertureStill stage="hero" priority />
            </InstrumentFrame>
            <a
              href="#lens"
              className="mt-5 inline-flex min-h-[44px] items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-brass)]"
            >
              Follow the aperture
              <ArrowDownIcon aria-hidden="true" className="h-4 w-4" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
};

export default LandingHero;
```

- [ ] **Step 5: Run the tests, format/lint, commit**

Run: `npx vitest run src/components/marketing/sections/LandingNavbar.test.jsx src/components/marketing/sections/LandingHero.test.jsx`
Expected: PASS. Format/lint the four files, then:

```bash
git add frontend/src/components/marketing/sections/LandingNavbar.jsx frontend/src/components/marketing/sections/LandingNavbar.test.jsx frontend/src/components/marketing/sections/LandingHero.jsx frontend/src/components/marketing/sections/LandingHero.test.jsx
git commit -m "feat: rebuild landing navigation and aperture hero"
```

---

### Task 7: Evidence Flow and product proof sections

**Files:**
- Create: `frontend/src/components/marketing/sections/ProductVisuals.jsx`
- Create: `frontend/src/components/marketing/sections/EvidenceFlowSection.jsx`
- Create: `frontend/src/components/marketing/sections/EvidenceFlowSection.test.jsx`
- Create: `frontend/src/components/marketing/sections/ProductProofSection.jsx`
- Create: `frontend/src/components/marketing/sections/ProductProofSection.test.jsx`

**Interfaces:**
- `ProductVisuals.jsx` exports `SourcePlate`, `ScanPlate`, `EvidencePlate`, `GatePlate`, and `MechanicsPlate`. They render static DOM only, contain no focusable controls, and use sample data.
- `EvidenceFlowSection({ probe = probeWebGL2, loadScene })` owns sticky/stacked detection, scroll progress, active stage, and the stage controls. In sticky mode it renders exactly one `ApertureCanvas` and four stage buttons; in stacked mode it renders four `ApertureStill` images and no stage buttons or canvas container.
- `ProductProofSection()` renders four alternating plates from `productPlates` and the exact microcopy `Illustrative product views · sample data`.
- All four acts' copy is always in the DOM in sticky mode; inactive acts use opacity/pointer-events only, never `display: none` or `aria-hidden`.

- [ ] **Step 1: Write the failing Evidence Flow and Product Proof tests**

Create `EvidenceFlowSection.test.jsx`:

```jsx
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import EvidenceFlowSection from "./EvidenceFlowSection";

const setViewport = (width, height) => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
};

const setMatchMedia = (matches) => {
  window.matchMedia = vi.fn((query) => ({
    matches,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
};

beforeEach(() => {
  setViewport(1440, 900);
  setMatchMedia(false);
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  vi.restoreAllMocks();
});

const acts = [
  "Start with the source.",
  "Fourteen integrations. One schema.",
  "A finding keeps its receipt.",
  "Only changed code can block a merge.",
];

describe("EvidenceFlowSection", () => {
  it("renders four stacked stills and no stage controls when motion is reduced", () => {
    setMatchMedia(true);
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    for (const title of acts) expect(screen.getByText(title)).toBeInTheDocument();
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByTestId("aperture-live")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /01 Signal/ })).not.toBeInTheDocument();
  });

  it("renders four stacked stills on a small viewport", () => {
    setViewport(390, 844);
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: /02 Scan/ })).not.toBeInTheDocument();
  });

  it("keeps all act copy in the DOM and marks the active stage in sticky mode", async () => {
    render(<EvidenceFlowSection probe={() => true} loadScene={() => new Promise(() => {})} />);
    await waitFor(() => expect(screen.getByTestId("aperture-live")).toBeInTheDocument());
    for (const title of acts) expect(screen.getByText(title)).toBeInTheDocument();
    const first = screen.getByRole("button", { name: "01 Signal" });
    const third = screen.getByRole("button", { name: "03 Evidence" });
    expect(first).toHaveAttribute("aria-current", "step");
    fireEvent.click(third);
    expect(third).toHaveAttribute("aria-current", "step");
    expect(first).not.toHaveAttribute("aria-current");
    expect(window.scrollTo).toHaveBeenCalled();
    expect(screen.getByText("APERTURE / EVIDENCE")).toBeInTheDocument();
  });

  it("falls back to the stacked layout when WebGL 2 is unavailable", () => {
    render(<EvidenceFlowSection probe={() => false} loadScene={() => new Promise(() => {})} />);
    expect(screen.getAllByRole("img")).toHaveLength(4);
    expect(screen.queryByTestId("aperture-live")).not.toBeInTheDocument();
  });
});
```

Create `ProductProofSection.test.jsx`:

```jsx
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import ProductProofSection from "./ProductProofSection";

describe("ProductProofSection", () => {
  it("renders four real product plates with honest microcopy", () => {
    render(<ProductProofSection />);
    expect(screen.getByRole("heading", { name: "Built like an instrument." })).toBeInTheDocument();
    for (const title of [
      "Point ONYX at a repository.",
      "A finding is more than a line number.",
      "A verdict where the work happens.",
      "Security we can defend.",
    ]) {
      expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    }
    expect(screen.getAllByText("Illustrative product views · sample data").length).toBeGreaterThanOrEqual(4);
    expect(screen.getByText("github.com/acme/app")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    expect(screen.getByText("changed_files")).toBeInTheDocument();
    expect(screen.getByText("SHA-256 hash + scopes")).toBeInTheDocument();
    expect(screen.queryByText(/trusted by/i)).not.toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `npx vitest run src/components/marketing/sections/EvidenceFlowSection.test.jsx src/components/marketing/sections/ProductProofSection.test.jsx`
Expected: FAIL — section files missing.

- [ ] **Step 3: Implement `ProductVisuals.jsx`**

```jsx
const rowClass =
  "flex items-baseline justify-between gap-3 border-b border-[var(--onyx-line)] py-2 last:border-0";
const labelClass = "font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]";
const valueClass = "text-right text-[11px] text-[var(--onyx-bone)]";

const scanRows = [
  { name: "Semgrep", state: "Running", tone: "text-[var(--onyx-brass)]" },
  { name: "Bandit", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "CodeQL", state: "Skipped · no host binary", tone: "text-[var(--onyx-fog)]" },
  { name: "Detect Secrets", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "Trivy", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "OWASP ZAP", state: "Skipped · not configured", tone: "text-[var(--onyx-fog)]" },
];

export const SourcePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        NEW PROJECT / SOURCE
      </span>
      <span className="rounded-full border border-[var(--onyx-jade)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-jade)]">
        Read-only
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>Repository</span>
        <span className={valueClass}>github.com/acme/app</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Branch</span>
        <span className={valueClass}>main</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Visibility</span>
        <span className={valueClass}>Private</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>GitHub connection</span>
        <span className={valueClass}>Connected · read-only</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Category</span>
        <span className={valueClass}>Web application · suggested</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Manual token entry remains when OAuth is not configured.
    </p>
  </div>
);

export const ScanPlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        SCAN / PARALLEL RUN
      </span>
      <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
        6 of 14 shown
      </span>
    </div>
    <div>
      {scanRows.map((scanner) => (
        <div key={scanner.name} className={rowClass}>
          <span className="text-[11px] text-[var(--onyx-bone)]">{scanner.name}</span>
          <span className={`font-mono text-[9px] uppercase tracking-[0.08em] ${scanner.tone}`}>
            {scanner.state}
          </span>
        </div>
      ))}
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Missing binaries are reported as skipped, never replaced.
    </p>
  </div>
);

export const EvidencePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        FINDING / EVIDENCE
      </span>
      <span className="rounded-full border border-[var(--onyx-crimson)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-crimson)]">
        High
      </span>
    </div>
    <dl>
      <div className={rowClass}>
        <dt className={labelClass}>scanner</dt>
        <dd className={valueClass}>semgrep</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>rule</dt>
        <dd className={valueClass}>python.lang.security.audit</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>file_path:line</dt>
        <dd className={valueClass}>app/auth.py:42</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>cwe_id</dt>
        <dd className={valueClass}>CWE-89</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>severity</dt>
        <dd className={valueClass}>high</dd>
      </div>
    </dl>
    <div className="mt-3 border-t border-[var(--onyx-line)] pt-2">
      <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-brass)]">
        audit_event · SECRET_RESPONSE_UPDATED
      </p>
      <p className="mt-1 font-mono text-[9px] text-[var(--onyx-fog)]">hash 9f2a…c41d · sample data</p>
    </div>
  </div>
);

export const GatePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        GATE / gate-v1
      </span>
      <span className="rounded-full border border-[var(--onyx-crimson)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-crimson)]">
        Failed
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>changed_files</span>
        <span className={valueClass}>12</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>new_by_severity</span>
        <span className={valueClass}>critical 1 · high 2</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>gate_id</span>
        <span className={valueClass}>gate_7f3c…</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>status</span>
        <span className={valueClass}>failed</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>SARIF</span>
        <span className={valueClass}>onyx.sarif · 2.1.0</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Changed files only · fails new critical and high findings by default.
    </p>
  </div>
);

export const MechanicsPlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        MECHANICS / SPEC SHEET
      </span>
      <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
        verified
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>API tokens</span>
        <span className={valueClass}>SHA-256 hash + scopes</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Integration credentials</span>
        <span className={valueClass}>enc:v1 field encryption</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Jira URLs</span>
        <span className={valueClass}>SSRF-validated</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>GitHub OAuth</span>
        <span className={valueClass}>Optional · read-only use</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      AI narrative is optional; deterministic scores stay in code.
    </p>
  </div>
);
```

- [ ] **Step 4: Implement `EvidenceFlowSection.jsx`**

```jsx
import { useEffect, useRef, useState } from "react";
import { apertureActs } from "../landingContent";
import { getApertureState } from "../aperture/apertureState";
import { canUseAperture, probeWebGL2 } from "../aperture/capability";
import ApertureCanvas from "../aperture/ApertureCanvas";
import ApertureStill from "../aperture/ApertureStill";
import { InstrumentFrame, ProductPlate, SectionIntro } from "../primitives";
import { EvidencePlate, GatePlate, ScanPlate, SourcePlate } from "./ProductVisuals";

const ACTS = ["Signal", "Scan", "Evidence", "Gate"];
const PLATE_LABELS = ["SOURCE", "SCAN", "EVIDENCE", "GATE"];
const PLATE_COMPONENTS = {
  source: SourcePlate,
  scan: ScanPlate,
  evidence: EvidencePlate,
  gate: GatePlate,
};

const actPlate = (plate, index) => {
  const Visual = PLATE_COMPONENTS[plate] ?? SourcePlate;
  return (
    <ProductPlate label={`PLATE ${String(index + 1).padStart(2, "0")} / ${PLATE_LABELS[index]}`}>
      <Visual />
    </ProductPlate>
  );
};

const EvidenceFlowSection = ({ probe = probeWebGL2, loadScene }) => {
  const scrollRef = useRef(null);
  const sceneApiRef = useRef(null);
  const stateRef = useRef(getApertureState(0));
  const stageRef = useRef(0);
  const progressRef = useRef(0);
  const [sticky, setSticky] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    const update = () => {
      const reduced =
        window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      const base = canUseAperture({
        width: window.innerWidth,
        height: window.innerHeight,
        reducedMotion: reduced,
        webgl2: true,
      });
      setSticky(base && Boolean(probe()));
    };
    update();
    window.addEventListener("resize", update);
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    query?.addEventListener?.("change", update);
    return () => {
      window.removeEventListener("resize", update);
      query?.removeEventListener?.("change", update);
    };
  }, [probe]);

  useEffect(() => {
    if (!sticky) return undefined;
    const node = scrollRef.current;
    if (!node) return undefined;
    let frame = 0;
    const update = () => {
      frame = 0;
      const rect = node.getBoundingClientRect();
      const travel = Math.max(1, rect.height - window.innerHeight);
      const progress = Math.min(1, Math.max(0, -rect.top / travel));
      progressRef.current = progress;
      const next = getApertureState(progress);
      stateRef.current = next;
      sceneApiRef.current?.setState(next);
      if (next.stageIndex !== stageRef.current) {
        stageRef.current = next.stageIndex;
        setActiveIndex(next.stageIndex);
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      if (frame) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [sticky]);

  const selectStage = (index) => {
    const reduced =
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    setActiveIndex(index);
    stageRef.current = index;
    if (!sticky) {
      stateRef.current = getApertureState(index / 4, { stacked: true });
      sceneApiRef.current?.setState(stateRef.current, { immediate: true });
      return;
    }
    const node = scrollRef.current;
    if (!node) return;
    const rect = node.getBoundingClientRect();
    const travel = Math.max(1, rect.height - window.innerHeight);
    const progress = index === 0 ? 0 : index / 4 + 0.02;
    window.scrollTo({
      top: window.scrollY + rect.top + travel * progress,
      behavior: reduced ? "auto" : "smooth",
    });
  };

  return (
    <section id="lens" aria-labelledby="lens-title" className="border-b border-[var(--onyx-line)]">
      <div className="mx-auto max-w-[1320px] px-6 pt-24 md:pt-32">
        <SectionIntro
          eyebrow="THE APERTURE"
          title="From raw code to sealed evidence."
          titleId="lens-title"
          intro="Follow one change from source to a gated merge."
          meta="One lens. Four states. No scroll hijacking."
        />
      </div>

      {sticky ? (
        <div ref={scrollRef} className="relative mt-12 h-[400vh]">
          <div className="sticky top-0 flex h-screen items-center overflow-hidden">
            <div className="mx-auto grid w-full max-w-[1320px] gap-10 px-6 lg:grid-cols-[1.05fr_0.95fr] lg:items-center">
              <div>
                <div className="relative min-h-[21rem]">
                  {apertureActs.map((act, index) => (
                    <article
                      key={act.id}
                      className={`absolute inset-0 transition-opacity duration-300 ${
                        activeIndex === index ? "opacity-100" : "pointer-events-none opacity-0"
                      }`}
                    >
                      <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
                        ACT {act.index} / {act.stage}
                      </p>
                      <h3 className="mt-4 max-w-[20ch] font-display text-[clamp(2rem,3.2vw,3.25rem)] leading-[0.98] tracking-tight text-[var(--onyx-bone)]">
                        {act.title}
                      </h3>
                      <p className="mt-4 max-w-[52ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                        {act.copy}
                      </p>
                    </article>
                  ))}
                </div>

                <ol className="mt-8 flex flex-wrap gap-2" aria-label="Aperture stages">
                  {apertureActs.map((act, index) => (
                    <li key={act.id}>
                      <button
                        type="button"
                        onClick={() => selectStage(index)}
                        aria-current={activeIndex === index ? "step" : undefined}
                        className={`inline-flex min-h-[44px] items-center gap-2 rounded-onyx border px-3 font-mono text-[10px] uppercase tracking-[0.12em] transition-colors ${
                          activeIndex === index
                            ? "border-[var(--onyx-brass)] bg-[var(--onyx-brass-soft)] text-[var(--onyx-bone)]"
                            : "border-[var(--onyx-line-strong)] text-[var(--onyx-fog)] hover:border-[var(--onyx-brass)] hover:text-[var(--onyx-bone)]"
                        }`}
                      >
                        <span aria-hidden="true">{act.index}</span>
                        {ACTS[index]}
                      </button>
                    </li>
                  ))}
                </ol>

                <p className="mt-4 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
                  APERTURE / {ACTS[activeIndex].toUpperCase()}
                </p>
              </div>

              <div>
                <InstrumentFrame label="ONYX / APERTURE / LIVE">
                  <ApertureCanvas
                    stage={apertureActs[activeIndex].id}
                    stateRef={stateRef}
                    sceneApiRef={sceneApiRef}
                    loadScene={loadScene}
                  />
                </InstrumentFrame>
                <div className="mt-4">{actPlate(apertureActs[activeIndex].plate, activeIndex)}</div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="mx-auto max-w-[1320px] space-y-16 px-6 py-16 md:py-24">
          {apertureActs.map((act, index) => (
            <article key={act.id} className="grid gap-8 lg:grid-cols-[0.9fr_1.1fr] lg:items-start">
              <div>
                <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
                  ACT {act.index} / {act.stage}
                </p>
                <h3 className="mt-4 max-w-[20ch] font-display text-3xl leading-[1] tracking-tight text-[var(--onyx-bone)] md:text-4xl">
                  {act.title}
                </h3>
                <p className="mt-4 max-w-[54ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                  {act.copy}
                </p>
              </div>
              <div>
                <InstrumentFrame label={`ONYX / APERTURE / ${act.index}`}>
                  <ApertureStill stage={act.id} alt={act.stillAlt} />
                </InstrumentFrame>
                <div className="mt-4">{actPlate(act.plate, index)}</div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
};

export default EvidenceFlowSection;
```

- [ ] **Step 5: Implement `ProductProofSection.jsx`**

```jsx
import { productPlates } from "../landingContent";
import { ProductPlate, SectionIntro } from "../primitives";
import {
  EvidencePlate,
  GatePlate,
  MechanicsPlate,
  SourcePlate,
} from "./ProductVisuals";

const PLATE_COMPONENTS = {
  source: SourcePlate,
  evidence: EvidencePlate,
  gate: GatePlate,
  mechanics: MechanicsPlate,
};

const ProductProofSection = () => (
  <section id="product" aria-labelledby="product-title" className="border-b border-[var(--onyx-line)] py-24 md:py-32">
    <div className="mx-auto max-w-[1320px] px-6">
      <SectionIntro
        eyebrow="INSIDE ONYX"
        title="Built like an instrument."
        titleId="product-title"
        intro="Real product surfaces, not concept screens."
        meta="Illustrative product views · sample data"
      />

      <div className="mt-16 space-y-20">
        {productPlates.map((plate, index) => {
          const Visual = PLATE_COMPONENTS[plate.type] ?? SourcePlate;
          return (
            <article
              key={plate.id}
              className="grid gap-8 lg:grid-cols-2 lg:items-center lg:gap-14"
            >
              <div className={index % 2 === 1 ? "lg:order-2" : undefined}>
                <ProductPlate
                  label={`PLATE ${plate.index} / ${plate.eyebrow.toUpperCase()}`}
                  caption={plate.title}
                >
                  <Visual />
                </ProductPlate>
              </div>
              <div className={index % 2 === 1 ? "lg:order-1" : undefined}>
                <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
                  {plate.index} / {plate.eyebrow}
                </p>
                <h3 className="mt-4 max-w-[24ch] font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-bone)] md:text-4xl">
                  {plate.title}
                </h3>
                <p className="mt-4 max-w-[58ch] text-sm leading-relaxed text-[var(--onyx-fog)] md:text-[15px]">
                  {plate.copy}
                </p>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  </section>
);

export default ProductProofSection;
```

- [ ] **Step 6: Run the tests, format/lint, commit**

Run: `npx vitest run src/components/marketing/sections/EvidenceFlowSection.test.jsx src/components/marketing/sections/ProductProofSection.test.jsx`
Expected: PASS. Format/lint the five files, then:

```bash
git add frontend/src/components/marketing/sections/ProductVisuals.jsx frontend/src/components/marketing/sections/EvidenceFlowSection.jsx frontend/src/components/marketing/sections/EvidenceFlowSection.test.jsx frontend/src/components/marketing/sections/ProductProofSection.jsx frontend/src/components/marketing/sections/ProductProofSection.test.jsx
git commit -m "feat: add aperture evidence flow and product proof"
```

---

### Task 8: Field Manual paper band with six intents

**Files:**
- Create: `frontend/src/components/marketing/sections/FieldManualSection.jsx`
- Create: `frontend/src/components/marketing/sections/FieldManualSection.test.jsx`

**Interfaces:**
- `FieldManualSection()` renders `id="field-manual"` on a `.onyx-paper` band and imports `fieldManualIntents` directly.
- The intent index is an ARIA tablist with roving `tabindex`, `aria-selected`, `aria-controls`, and panels with `role="tabpanel"` and `aria-labelledby`. Arrow keys wrap, Home/End jump, Escape returns focus to the active tab, and activation follows focus.
- Each panel renders the intent title, description, prerequisites, every command in a `CodeBlock`, outcome text, and every `docsHrefs` link.

- [ ] **Step 1: Write the failing Field Manual tests**

Create `FieldManualSection.test.jsx`:

```jsx
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import FieldManualSection from "./FieldManualSection";
import { COPY_FAILED_MESSAGE } from "../primitives";

const setClipboard = (writeText) => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: writeText === undefined ? undefined : { writeText },
  });
};

const renderSection = () =>
  render(
    <MemoryRouter>
      <FieldManualSection />
    </MemoryRouter>
  );

beforeEach(() => {
  setClipboard(vi.fn().mockResolvedValue(undefined));
});

afterEach(() => {
  vi.restoreAllMocks();
  setClipboard(undefined);
});

describe("FieldManualSection", () => {
  it("renders the six intents with roving tabindex and keyboard navigation", () => {
    renderSection();
    const labels = [
      "Before I push",
      "On every PR",
      "In my CI",
      "Fix locally",
      "With an AI agent",
      "Self-host",
    ];
    for (const label of labels) expect(screen.getByRole("tab", { name: label })).toBeInTheDocument();
    const first = screen.getByRole("tab", { name: "Before I push" });
    expect(first).toHaveAttribute("aria-selected", "true");
    expect(first).toHaveAttribute("tabindex", "0");

    fireEvent.keyDown(first, { key: "ArrowDown" });
    const second = screen.getByRole("tab", { name: "On every PR" });
    expect(second).toHaveAttribute("aria-selected", "true");
    expect(second).toHaveFocus();
    expect(first).toHaveAttribute("tabindex", "-1");

    fireEvent.keyDown(second, { key: "End" });
    const last = screen.getByRole("tab", { name: "Self-host" });
    expect(last).toHaveAttribute("aria-selected", "true");
    expect(last).toHaveFocus();

    fireEvent.keyDown(last, { key: "Home" });
    expect(screen.getByRole("tab", { name: "Before I push" })).toHaveFocus();

    fireEvent.keyDown(screen.getByRole("tab", { name: "Before I push" }), {
      key: "ArrowUp",
    });
    expect(screen.getByRole("tab", { name: "Self-host" })).toHaveFocus();

    fireEvent.keyDown(screen.getByRole("tab", { name: "Self-host" }), { key: "Escape" });
    expect(screen.getByRole("tab", { name: "Self-host" })).toHaveFocus();
  });

  it("shows the selected intent commands and reference links", () => {
    renderSection();
    fireEvent.click(screen.getByRole("tab", { name: "In my CI" }));
    expect(
      screen.getByRole("heading", { name: "Call the gate from any CI." })
    ).toBeInTheDocument();
    expect(screen.getByText(/\/api\/ci\/gate/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "CI gate API reference" });
    expect(link).toHaveAttribute("href", "/documentation#ci-gate-api");
  });

  it("copies only the fixed command and announces success", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Copied Working tree scan" })).toBeInTheDocument()
    );
  });

  it("announces the exact failure copy when the clipboard rejects", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    renderSection();
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `npx vitest run src/components/marketing/sections/FieldManualSection.test.jsx`
Expected: FAIL — component missing.

- [ ] **Step 3: Implement `FieldManualSection.jsx`**

```jsx
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { fieldManualIntents } from "../fieldManualData";
import { CodeBlock, SectionIntro } from "../primitives";

const FieldManualSection = () => {
  const [activeId, setActiveId] = useState(fieldManualIntents[0].id);
  const tabRefs = useRef({});
  const active = fieldManualIntents.find((intent) => intent.id === activeId) ?? fieldManualIntents[0];

  const activate = (intent) => {
    setActiveId(intent.id);
    tabRefs.current[intent.id]?.focus();
  };

  const onKeyDown = (event, index) => {
    const lastIndex = fieldManualIntents.length - 1;
    let nextIndex = null;
    if (event.key === "ArrowDown" || event.key === "ArrowRight") nextIndex = index === lastIndex ? 0 : index + 1;
    if (event.key === "ArrowUp" || event.key === "ArrowLeft") nextIndex = index === 0 ? lastIndex : index - 1;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = lastIndex;
    if (event.key === "Escape") {
      event.preventDefault();
      tabRefs.current[activeId]?.focus();
      return;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    activate(fieldManualIntents[nextIndex]);
  };

  return (
    <section id="field-manual" aria-labelledby="field-manual-title" className="onyx-paper py-24 md:py-32">
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="FIELD MANUAL / EDITION 01"
          title="Run ONYX anywhere."
          titleId="field-manual-title"
          intro="Six paths from a local checkout to a gated merge. Every command is copyable."
          meta="Fixed commands · no API data interpolated"
          tone="paper"
        />

        <div className="mt-12 grid gap-8 lg:grid-cols-[0.82fr_1.18fr] lg:gap-12">
          <div
            role="tablist"
            aria-label="Field Manual intents"
            aria-orientation="vertical"
            className="grid grid-cols-2 gap-2 lg:grid-cols-1 lg:gap-0 lg:border-t lg:border-[var(--onyx-ink-line)]"
          >
            {fieldManualIntents.map((intent, index) => {
              const selected = intent.id === activeId;
              return (
                <button
                  key={intent.id}
                  ref={(node) => {
                    tabRefs.current[intent.id] = node;
                  }}
                  type="button"
                  role="tab"
                  id={`intent-tab-${intent.id}`}
                  aria-selected={selected}
                  aria-controls={`intent-panel-${intent.id}`}
                  tabIndex={selected ? 0 : -1}
                  onClick={() => activate(intent)}
                  onKeyDown={(event) => onKeyDown(event, index)}
                  className={`min-h-[44px] border p-3 text-left transition-colors lg:border-x-0 lg:border-t-0 lg:border-b ${
                    selected
                      ? "border-[var(--onyx-ink)] bg-[var(--onyx-ink)] text-[var(--onyx-paper)]"
                      : "border-[var(--onyx-ink-line)] bg-transparent text-[var(--onyx-ink)] hover:bg-[var(--onyx-paper-raised)]"
                  }`}
                >
                  <span className="font-mono text-[9px] uppercase tracking-[0.14em] opacity-70">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="mt-1 block text-sm font-medium">{intent.label}</span>
                  <span className="mt-1 hidden text-[11px] leading-snug opacity-70 lg:block">
                    {intent.role}
                  </span>
                </button>
              );
            })}
          </div>

          <div
            role="tabpanel"
            id={`intent-panel-${active.id}`}
            aria-labelledby={`intent-tab-${active.id}`}
            className="paper-card p-5 md:p-8"
          >
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass-ink)]">
              {active.label} / {active.role}
            </p>
            <h3 className="mt-4 font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-ink)] md:text-4xl">
              {active.title}
            </h3>
            <p className="mt-4 max-w-[62ch] text-sm leading-relaxed text-[var(--onyx-ink-muted)]">
              {active.description}
            </p>

            <div className="mt-6 border-t border-[var(--onyx-ink-line)] pt-5">
              <h4 className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass-ink)]">
                Before you run it
              </h4>
              <ul className="mt-3 space-y-2">
                {active.prerequisites.map((item) => (
                  <li
                    key={item}
                    className="flex gap-2 text-xs leading-relaxed text-[var(--onyx-ink-muted)]"
                  >
                    <span aria-hidden="true" className="mt-2 h-px w-3 flex-shrink-0 bg-[var(--onyx-brass-ink)]" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-6 space-y-4">
              {active.commands.map((command) => (
                <CodeBlock
                  key={command.id}
                  label={command.label}
                  code={command.code}
                  note={command.note}
                />
              ))}
            </div>

            <div className="mt-6 border-t border-[var(--onyx-ink-line)] pt-4">
              <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass-ink)]">
                Expected outcome
              </p>
              <p className="mt-2 text-xs leading-relaxed text-[var(--onyx-ink-muted)]">
                {active.outcome}
              </p>
            </div>

            <div className="mt-5 flex flex-wrap gap-x-5 gap-y-2">
              {active.docsHrefs.map((link) => (
                <Link
                  key={link.href}
                  to={link.href}
                  className="inline-flex min-h-[44px] items-center gap-2 text-sm font-medium text-[var(--onyx-brass-ink)] underline decoration-[var(--onyx-ink-line)] underline-offset-4 hover:decoration-[var(--onyx-brass-ink)]"
                >
                  {link.label}
                  <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
                </Link>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};

export default FieldManualSection;
```

- [ ] **Step 4: Run tests, format/lint, commit**

Run: `npx vitest run src/components/marketing/sections/FieldManualSection.test.jsx`
Expected: PASS. Format/lint the two files, then:

```bash
git add frontend/src/components/marketing/sections/FieldManualSection.jsx frontend/src/components/marketing/sections/FieldManualSection.test.jsx
git commit -m "feat: add the six-intent field manual"
```

---

### Task 9: Coverage, pricing, closing CTA, and footer

**Files:**
- Create: `frontend/src/components/marketing/sections/CoverageSection.jsx`
- Create: `frontend/src/components/marketing/sections/CoverageSection.test.jsx`
- Replace: `frontend/src/components/marketing/sections/PricingSection.jsx`
- Create: `frontend/src/components/marketing/sections/ClosingCtaSection.jsx`
- Replace: `frontend/src/components/marketing/sections/LandingFooter.jsx`
- Create: `frontend/src/components/marketing/sections/LandingSections.test.jsx`

**Interfaces:**
- `CoverageSection()` owns the only public data fetch: one abortable `GET /api/stats/public` with `credentials: "omit"`. Zero, null, missing, non-numeric, and failure values render `—`. It renders all 14 scanner names, six category groups, four limits, 10 framework names, and `frameworkDisclaimer`.
- `PricingSection({ id })` keeps the three existing plans and actions (`register`, `docs`, `github`) and the heading “Free to use. No paid tiers.”
- `ClosingCtaSection()` renders `id="start"`, the H2 “Make every merge provable.”, primary `/register`, secondary scroll to `#field-manual`, and tertiary `/documentation`.
- `LandingFooter()` uses the new anchors, keeps the lockup and legal links, uses `target="_blank"` and `rel="noopener noreferrer"` for GitHub, and keeps the current-year copyright.

- [ ] **Step 1: Write the failing coverage test**

Create `CoverageSection.test.jsx`:

```jsx
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import CoverageSection from "./CoverageSection";
import { frameworkDisclaimer } from "../landingContent";

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("CoverageSection", () => {
  it("renders every scanner, the limits, frameworks, and the disclaimer", async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 1204,
        total_vulnerabilities: 318,
        total_users: 42,
        uptime_percentage: 99.9,
      }),
    });
    render(<CoverageSection />);
    expect(
      screen.getByRole("heading", { name: "Fourteen integrations. No black boxes." })
    ).toBeInTheDocument();
    for (const name of [
      "Semgrep",
      "Bandit",
      "CodeQL",
      "AI App Security",
      "GitLeaks",
      "Detect Secrets",
      "SOPS",
      "Safety",
      "Dependency Governance",
      "Trivy",
      "OWASP ZAP",
      "Nuclei",
      "Checkov",
      "Lynis",
    ]) {
      expect(screen.getByText(name)).toBeInTheDocument();
    }
    expect(screen.getByText("Missing scanner binaries are skipped and omitted from scanners_used.")).toBeInTheDocument();
    expect(screen.getByText("OWASP Top 10")).toBeInTheDocument();
    expect(screen.getByText("CIS")).toBeInTheDocument();
    expect(screen.getByText(frameworkDisclaimer)).toBeInTheDocument();
    expect(screen.queryByText("🔍")).not.toBeInTheDocument();
    expect(await screen.findByText("1,204")).toBeInTheDocument();
    expect(screen.getByText("99.9%")).toBeInTheDocument();
  });

  it("renders an em dash for zero or missing values", async () => {
    fetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 0,
        total_vulnerabilities: null,
        total_users: 0,
        uptime_percentage: 0,
      }),
    });
    render(<CoverageSection />);
    await waitFor(() => expect(screen.getAllByText("—")).toHaveLength(4));
  });

  it("renders an em dash on failure and aborts the request on unmount", async () => {
    let signal;
    fetch.mockImplementation((url, options) => {
      signal = options.signal;
      return Promise.reject(new Error("offline"));
    });
    const { unmount } = render(<CoverageSection />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    expect(screen.getAllByText("—")).toHaveLength(4);
    unmount();
    expect(signal.aborted).toBe(true);
  });
});
```

- [ ] **Step 2: Implement `CoverageSection.jsx`**

```jsx
import { useEffect, useState } from "react";
import { complianceFrameworks, scanners } from "../landingPageData";
import { aggregateFields, frameworkDisclaimer, honestLimits, scannerCategories } from "../landingContent";
import { SectionIntro } from "../primitives";

const RUNTIME_LABELS = {
  Semgrep: "Installed on demand",
  Bandit: "Ships with backend",
  CodeQL: "Requires host binary/CLI",
  "AI App Security": "Ships with backend",
  GitLeaks: "Requires host binary/CLI",
  "Detect Secrets": "Ships with backend",
  SOPS: "Host CLI when available",
  Safety: "Ships with backend",
  "Dependency Governance": "Ships with backend",
  Trivy: "Requires host binary/CLI",
  "OWASP ZAP": "Requires host binary/CLI",
  Nuclei: "Requires host binary/CLI",
  Checkov: "Requires host binary/CLI",
  Lynis: "Requires host binary/CLI",
};

const formatValue = (key, value) => {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number) || number === 0) return "—";
  if (key === "uptime_percentage") {
    return `${number.toLocaleString("en-US", { maximumFractionDigits: 1 })}%`;
  }
  return number.toLocaleString("en-US");
};

const CoverageSection = () => {
  const [stats, setStats] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    fetch("/api/stats/public", { signal: controller.signal, credentials: "omit" })
      .then((response) => {
        if (!response.ok) throw new Error("Stats unavailable");
        return response.json();
      })
      .then((data) => {
        if (mounted) setStats(data);
      })
      .catch(() => {
        if (mounted) setStats(null);
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  return (
    <section id="coverage" aria-labelledby="coverage-title" className="border-b border-[var(--onyx-line)] py-24 md:py-32">
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="COVERAGE & LIMITS"
          title="Fourteen integrations. No black boxes."
          titleId="coverage-title"
          intro="What runs, what is optional, and where the limits are."
          meta="Availability verified against backend scanner registration"
        />

        <div className="mt-14 grid gap-px overflow-hidden border-y border-[var(--onyx-line)] bg-[var(--onyx-line)] md:grid-cols-2 lg:grid-cols-3">
          {scannerCategories.map((category) => (
            <div key={category} className="bg-[var(--onyx-canvas)] p-5">
              <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
                {category}
              </h3>
              <ul className="mt-4 space-y-3">
                {scanners
                  .filter((scanner) => scanner.category === category)
                  .map((scanner) => (
                    <li key={scanner.name} className="border-t border-[var(--onyx-line)] pt-3">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="text-sm text-[var(--onyx-bone)]">{scanner.name}</span>
                        <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
                          {RUNTIME_LABELS[scanner.name]}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] leading-relaxed text-[var(--onyx-fog)]">
                        {scanner.what}
                      </p>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-16 grid gap-12 lg:grid-cols-[1fr_0.9fr]">
          <div>
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Honest limits
            </h3>
            <ul className="mt-4 border-t border-[var(--onyx-line)]">
              {honestLimits.map((limit) => (
                <li
                  key={limit}
                  className="border-b border-[var(--onyx-line)] py-3 text-sm leading-relaxed text-[var(--onyx-fog)]"
                >
                  {limit}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Framework mappings
            </h3>
            <ul className="mt-4 grid grid-cols-2 gap-px border border-[var(--onyx-line)] bg-[var(--onyx-line)]">
              {complianceFrameworks.map((framework) => (
                <li
                  key={framework.name}
                  className="bg-[var(--onyx-canvas)] px-3 py-3 font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]"
                >
                  {framework.name}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-xs leading-relaxed text-[var(--onyx-fog)]">{frameworkDisclaimer}</p>
          </div>
        </div>

        <div className="mt-16 border border-[var(--onyx-line-strong)]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--onyx-line)] px-4 py-3">
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Public instance / live aggregate
            </h3>
            <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
              GET /api/stats/public
            </span>
          </div>
          <dl className="grid grid-cols-2 md:grid-cols-4">
            {aggregateFields.map((field) => (
              <div key={field.key} className="border-b border-[var(--onyx-line)] p-4 last:border-b-0 md:border-b-0 md:border-r md:last:border-r-0">
                <dt className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
                  {field.label}
                </dt>
                <dd className="mt-2 font-display text-3xl tracking-tight text-[var(--onyx-bone)]">
                  {formatValue(field.key, stats?.[field.key])}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
};

export default CoverageSection;
```

- [ ] **Step 3: Restyle `PricingSection.jsx`**

```jsx
import { useNavigate } from "react-router-dom";
import { pricingPlans } from "../landingPageData";
import { SectionIntro } from "../primitives";

const PricingSection = ({ id }) => {
  const navigate = useNavigate();

  const handleAction = (action) => {
    if (action === "register") {
      navigate("/register");
      return;
    }
    if (action === "docs") {
      navigate("/documentation");
      return;
    }
    if (action === "github") {
      window.open("https://github.com/Sagar4173/ONYX", "_blank", "noopener,noreferrer");
    }
  };

  return (
    <section id={id || "pricing"} aria-labelledby="pricing-title" className="border-b border-[var(--onyx-line)] py-24 md:py-32">
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="PRICING"
          title="Free to use. No paid tiers."
          titleId="pricing-title"
          intro="ONYX has no paid plans, trials, checkout, or billing. The hosted instance is free to use, and self-hosting costs only your own infrastructure and provider usage."
          meta="Three ways to run the same software"
        />

        <div className="mt-12 border-t border-[var(--onyx-line-strong)]">
          {pricingPlans.map((plan, index) => (
            <article
              key={plan.name}
              className="grid gap-6 border-b border-[var(--onyx-line)] py-8 md:grid-cols-[0.9fr_1.2fr_0.5fr] md:gap-10"
            >
              <div>
                <p className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
                  PLAN {String(index + 1).padStart(2, "0")}
                  {plan.popular ? " / PUBLIC INSTANCE" : ""}
                </p>
                <h3 className="mt-3 font-display text-3xl tracking-tight text-[var(--onyx-bone)]">
                  {plan.name}
                </h3>
                <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--onyx-brass)]">
                  {plan.period}
                </p>
                <p className="mt-4 text-sm leading-relaxed text-[var(--onyx-fog)]">{plan.description}</p>
              </div>

              <div className="flex flex-col justify-between gap-5">
                <p className="font-display text-5xl leading-none tracking-tight text-[var(--onyx-bone)]">
                  {plan.price}
                </p>
                <ul className="grid gap-2 sm:grid-cols-2 md:grid-cols-1">
                  {plan.features.map((feature) => (
                    <li key={feature} className="flex items-start gap-2 text-xs leading-relaxed text-[var(--onyx-fog)]">
                      <span aria-hidden="true" className="mt-2 h-px w-3 flex-shrink-0 bg-[var(--onyx-brass)]" />
                      {feature}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="flex items-start md:justify-end">
                <button
                  type="button"
                  onClick={() => handleAction(plan.action)}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] px-4 text-sm font-medium text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
                >
                  {plan.cta}
                </button>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
};

export default PricingSection;
```

- [ ] **Step 4: Implement `ClosingCtaSection.jsx`**

```jsx
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";

const ClosingCtaSection = () => {
  const scrollToFieldManual = () => {
    const reduced =
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    document.getElementById("field-manual")?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  return (
    <section id="start" aria-labelledby="start-title" className="border-b border-[var(--onyx-line)] py-24 md:py-32">
      <div className="mx-auto max-w-3xl px-6 text-center">
        <div aria-hidden="true" className="mx-auto mb-8 flex h-20 w-20 items-center justify-center rounded-full border border-[var(--onyx-brass)]/40">
          <div className="flex h-12 w-12 items-center justify-center rounded-full border border-[var(--onyx-line-strong)]">
            <div className="h-4 w-4 rotate-45 border border-[var(--onyx-brass)]" />
          </div>
        </div>
        <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
          START HERE
        </p>
        <h2
          id="start-title"
          className="mt-5 font-display text-[clamp(2.5rem,5vw,4.5rem)] leading-[0.96] tracking-tight text-[var(--onyx-bone)]"
        >
          Make every merge <em className="text-[var(--onyx-brass)]">provable</em>.
        </h2>
        <p className="mx-auto mt-5 max-w-xl text-sm leading-relaxed text-[var(--onyx-fog)] md:text-base">
          Scan the source, keep the evidence, and gate the pull request with the same software.
        </p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link
            to="/register"
            className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-onyx bg-[var(--onyx-bone)] px-5 text-sm font-semibold text-[var(--onyx-canvas)] transition-colors hover:bg-white"
          >
            Create account
            <ArrowRightIcon aria-hidden="true" className="h-4 w-4" />
          </Link>
          <button
            type="button"
            onClick={scrollToFieldManual}
            className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] px-5 text-sm font-medium text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
          >
            Run ONYX locally
          </button>
        </div>
        <Link
          to="/documentation"
          className="mt-6 inline-flex min-h-[44px] items-center gap-2 text-sm text-[var(--onyx-fog)] underline decoration-[var(--onyx-line-strong)] underline-offset-4 hover:text-[var(--onyx-bone)]"
        >
          Read the docs
          <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
        </Link>
      </div>
    </section>
  );
};

export default ClosingCtaSection;
```

- [ ] **Step 5: Replace `LandingFooter.jsx`**

```jsx
import { Link } from "react-router-dom";
import { OnyxLockup } from "../../common";

const footerLinks = {
  Product: [
    { name: "The Lens", to: "/#lens" },
    { name: "Product", to: "/#product" },
    { name: "Field Manual", to: "/#field-manual" },
    { name: "Coverage", to: "/#coverage" },
    { name: "Pricing", to: "/#pricing" },
  ],
  Resources: [
    { name: "Documentation", to: "/documentation" },
    { name: "Local scan", to: "/documentation#local-scan" },
    { name: "MCP", to: "/documentation#mcp" },
    { name: "Status", to: "/status" },
  ],
  Legal: [
    { name: "Terms", to: "/terms" },
    { name: "Privacy", to: "/privacy" },
    { name: "Data Policy", to: "/legal" },
    { name: "Contact", to: "/contact" },
  ],
};

const LandingFooter = () => (
  <footer className="border-t border-[var(--onyx-line)]">
    <div className="mx-auto max-w-[1320px] px-6 py-16">
      <div className="grid gap-12 md:grid-cols-4">
        <div>
          <Link
            to="/"
            aria-label="ONYX home"
            className="inline-flex min-h-[44px] items-center text-[var(--onyx-bone)]"
          >
            <OnyxLockup size={36} tagline={false} />
          </Link>
          <p className="mt-4 max-w-xs text-[13px] leading-relaxed text-[var(--onyx-fog)]">
            Security intelligence with its evidence attached.
          </p>
          <a
            href="https://github.com/Sagar4173/ONYX"
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-flex min-h-[44px] items-center text-[11px] uppercase tracking-[0.12em] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-brass)]"
          >
            GitHub repository
          </a>
        </div>

        {Object.entries(footerLinks).map(([title, links]) => (
          <div key={title}>
            <h3 className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-fog)]">
              {title}
            </h3>
            <ul className="mt-3">
              {links.map((item) => (
                <li key={item.name}>
                  <Link
                    to={item.to}
                    className="inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
                  >
                    {item.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="mt-12 flex flex-col items-start justify-between gap-4 border-t border-[var(--onyx-line)] pt-6 sm:flex-row sm:items-center">
        <p className="font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
          © {new Date().getFullYear()} ONYX Security Intelligence
        </p>
        <div className="flex gap-5">
          <Link
            to="/terms"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Terms
          </Link>
          <Link
            to="/privacy"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Privacy
          </Link>
          <Link
            to="/documentation"
            className="inline-flex min-h-[44px] items-center text-[11px] text-[var(--onyx-fog)] hover:text-[var(--onyx-bone)]"
          >
            Docs
          </Link>
        </div>
      </div>
    </div>
  </footer>
);

export default LandingFooter;
```

- [ ] **Step 6: Write and run the remaining section tests**

Create `LandingSections.test.jsx`:

```jsx
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import PricingSection from "./PricingSection";
import ClosingCtaSection from "./ClosingCtaSection";
import LandingFooter from "./LandingFooter";

const LocationProbe = () => {
  const location = useLocation();
  return <span data-testid="location">{location.pathname}</span>;
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("pricing, closing CTA, and footer", () => {
  it("keeps three honest $0 plans and their destinations", () => {
    render(
      <MemoryRouter>
        <PricingSection />
        <LocationProbe />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { name: "Free to use. No paid tiers." })).toBeInTheDocument();
    for (const plan of ["Hosted", "Self-hosted", "Source"]) {
      expect(screen.getByRole("heading", { name: plan })).toBeInTheDocument();
    }
    expect(screen.getAllByText("$0")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Read the docs" }));
    expect(screen.getByTestId("location")).toHaveTextContent("/documentation");
  });

  it("renders the closing CTA and scrolls to the field manual", () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    document.body.innerHTML = '<div id="field-manual"></div>';
    render(
      <MemoryRouter>
        <ClosingCtaSection />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { name: "Make every merge provable." })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute("href", "/register");
    expect(screen.getByRole("link", { name: "Read the docs" })).toHaveAttribute(
      "href",
      "/documentation"
    );
    fireEvent.click(screen.getByRole("button", { name: "Run ONYX locally" }));
    expect(scrollIntoView).toHaveBeenCalled();
  });

  it("renders the refined footer with new anchors and canonical GitHub", () => {
    render(
      <MemoryRouter>
        <LandingFooter />
      </MemoryRouter>
    );
    expect(screen.getByText("Security intelligence with its evidence attached.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "The Lens" })).toHaveAttribute("href", "/#lens");
    expect(screen.getByRole("link", { name: "Field Manual" })).toHaveAttribute(
      "href",
      "/#field-manual"
    );
    expect(screen.getByRole("link", { name: "Local scan" })).toHaveAttribute(
      "href",
      "/documentation#local-scan"
    );
    const github = screen.getByRole("link", { name: "GitHub repository" });
    expect(github).toHaveAttribute("href", "https://github.com/Sagar4173/ONYX");
    expect(github).toHaveAttribute("target", "_blank");
    expect(github).toHaveAttribute("rel", "noopener noreferrer");
  });
});
```

Run: `npx vitest run src/components/marketing/sections/CoverageSection.test.jsx src/components/marketing/sections/LandingSections.test.jsx`
Expected: PASS. Format/lint all changed files, then:

```bash
git add frontend/src/components/marketing/sections/CoverageSection.jsx frontend/src/components/marketing/sections/CoverageSection.test.jsx frontend/src/components/marketing/sections/PricingSection.jsx frontend/src/components/marketing/sections/ClosingCtaSection.jsx frontend/src/components/marketing/sections/LandingFooter.jsx frontend/src/components/marketing/sections/LandingSections.test.jsx
git commit -m "feat: rebuild coverage, pricing, closing cta, and footer"
```

---

### Task 10: Documentation Quick Start, anchors, and hash scrolling

**Files:**
- Create: `frontend/src/components/marketing/docs/QuickStartSection.jsx`
- Create: `frontend/src/components/marketing/docs/QuickStartSection.test.jsx`
- Modify: `frontend/src/components/marketing/DocumentationPage.jsx`
- Create: `frontend/src/components/marketing/DocumentationPage.test.jsx`

**Interfaces:**
- `QuickStartSection()` renders `id="quick-start"` on `.onyx-paper`, eyebrow `QUICK START / CHOOSE YOUR PATH`, heading `Start from the path you are on.`, and one compact entry per `fieldManualIntents` using the first command and every `docsHref`.
- `DocumentationPage` keeps the `ONYX Documentation` heading and every existing reference section/text. It adds `#quick-start`, `#pr-gate` (existing PR gate automation card), `#mcp` (existing MCP automation card), `#ci-gate-api` (existing API Endpoints section), and new anchored local workflow blocks `#local-scan`, `#pre-push-hook`, `#local-fix`, and `#self-host`.
- On `location.hash` change, `DocumentationPage` scrolls to `document.getElementById(hash)` without focusing or stealing keyboard focus.
- The page adds the skip link and `<main id="main-content" tabIndex={-1}>`.

- [ ] **Step 1: Write the failing Quick Start and Documentation tests**

Create `QuickStartSection.test.jsx`:

```jsx
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import QuickStartSection from "./QuickStartSection";
import { COPY_FAILED_MESSAGE } from "../primitives";

const setClipboard = (writeText) => {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: writeText === undefined ? undefined : { writeText },
  });
};

afterEach(() => {
  vi.restoreAllMocks();
  setClipboard(undefined);
});

describe("QuickStartSection", () => {
  it("renders the six shared intents with primary commands and docs anchors", () => {
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    const section = document.getElementById("quick-start");
    expect(section).toHaveClass("onyx-paper");
    expect(
      screen.getByRole("heading", { name: "Start from the path you are on." })
    ).toBeInTheDocument();
    for (const label of ["Before I push", "On every PR", "In my CI", "Fix locally", "With an AI agent", "Self-host"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByText("python -m cli.onyx scan --path .")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Local scan reference/ })).toHaveAttribute(
      "href",
      "/documentation#local-scan"
    );
  });

  it("copies the primary command and handles clipboard failure", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard(writeText);
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(writeText).toHaveBeenCalledWith("python -m cli.onyx scan --path .");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Copied Working tree scan" })).toBeInTheDocument()
    );
  });

  it("announces the exact failure copy", async () => {
    setClipboard(vi.fn().mockRejectedValue(new Error("denied")));
    render(
      <MemoryRouter>
        <QuickStartSection />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy Working tree scan" }));
    expect(await screen.findByText(COPY_FAILED_MESSAGE)).toBeInTheDocument();
  });
});
```

Create `DocumentationPage.test.jsx`:

```jsx
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DocumentationPage from "./DocumentationPage";
import { fieldManualIntents } from "./fieldManualData";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("DocumentationPage", () => {
  it("preserves the heading and existing content while adding anchors", () => {
    render(
      <MemoryRouter initialEntries={["/documentation"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    expect(screen.getByRole("heading", { level: 1, name: "ONYX Documentation" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick Start" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Start from the path you are on." })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "API Endpoints" })).toBeInTheDocument();
    expect(screen.getByText("/advanced-scanning/scan/comprehensive")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main-content"
    );
    expect(document.getElementById("main-content")).toBeInTheDocument();
    for (const anchor of [
      "quick-start",
      "local-scan",
      "pre-push-hook",
      "pr-gate",
      "ci-gate-api",
      "local-fix",
      "mcp",
      "self-host",
    ]) {
      expect(document.getElementById(anchor)).toBeInTheDocument();
    }
  });

  it("has an element for every docsHref declared by the shared intent data", () => {
    render(
      <MemoryRouter initialEntries={["/documentation"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    const anchors = new Set(
      fieldManualIntents.flatMap((intent) =>
        intent.docsHrefs.map((link) => link.href.replace("/documentation#", ""))
      )
    );
    for (const anchor of anchors) {
      expect(document.getElementById(anchor)).toBeInTheDocument();
    }
  });

  it("scrolls to the hash target on cold navigation", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <MemoryRouter initialEntries={["/documentation#local-scan"]}>
        <DocumentationPage />
      </MemoryRouter>
    );
    await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
    expect(scrollIntoView.mock.instances[0]).toBe(document.getElementById("local-scan"));
  });
});
```

- [ ] **Step 2: Run the tests to verify failure**

Run: `npx vitest run src/components/marketing/docs/QuickStartSection.test.jsx src/components/marketing/DocumentationPage.test.jsx`
Expected: FAIL — Quick Start missing and anchors absent.

- [ ] **Step 3: Implement `QuickStartSection.jsx`**

```jsx
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { fieldManualIntents } from "../fieldManualData";
import { CodeBlock } from "../primitives";

const QuickStartSection = () => (
  <section
    id="quick-start"
    aria-labelledby="quick-start-title"
    className="onyx-paper scroll-mt-24 border-b border-[var(--onyx-ink-line)] py-14"
  >
    <div className="mx-auto max-w-6xl px-6">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass-ink)]">
        QUICK START / CHOOSE YOUR PATH
      </p>
      <h2
        id="quick-start-title"
        className="mt-3 font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-ink)] md:text-4xl"
      >
        Start from the path you are on.
      </h2>

      <div className="mt-8 grid gap-px overflow-hidden border border-[var(--onyx-ink-line)] bg-[var(--onyx-ink-line)] md:grid-cols-2">
        {fieldManualIntents.map((intent) => {
          const primary = intent.commands[0];
          return (
            <article key={intent.id} className="bg-[var(--onyx-paper-raised)] p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-display text-xl tracking-tight text-[var(--onyx-ink)]">
                  {intent.title}
                </h3>
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-brass-ink)]">
                  {intent.label}
                </span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-[var(--onyx-ink-muted)]">
                {intent.role}
              </p>
              <div className="mt-4">
                <CodeBlock label={primary.label} code={primary.code} />
              </div>
              <div className="mt-3 flex flex-wrap gap-x-4">
                {intent.docsHrefs.map((link) => (
                  <Link
                    key={link.href}
                    to={link.href}
                    className="inline-flex min-h-[44px] items-center gap-1.5 text-xs font-medium text-[var(--onyx-brass-ink)] underline decoration-[var(--onyx-ink-line)] underline-offset-4"
                  >
                    {link.label}
                    <ArrowRightIcon aria-hidden="true" className="h-3 w-3" />
                  </Link>
                ))}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  </section>
);

export default QuickStartSection;
```

- [ ] **Step 4: Modify `DocumentationPage.jsx`**

Add imports:

```js
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import QuickStartSection from "./docs/QuickStartSection";
import { CodeBlock } from "./primitives";
import { fieldManualIntents } from "./fieldManualData";
```

Add module constants before the component:

```js
const intentById = Object.fromEntries(fieldManualIntents.map((intent) => [intent.id, intent]));

const commandsFor = (intentId, commandIds) => {
  const intent = intentById[intentId];
  if (!intent) return [];
  return intent.commands.filter((command) => commandIds.includes(command.id));
};

const localWorkflowBlocks = [
  {
    id: "local-scan",
    intentId: "before-push",
    commandIds: ["scan", "scan-staged"],
  },
  {
    id: "pre-push-hook",
    intentId: "before-push",
    commandIds: ["hooks-install"],
  },
  {
    id: "local-fix",
    intentId: "local-fix",
    commandIds: ["fix-dry", "fix-apply", "fix-tests"],
  },
  {
    id: "self-host",
    intentId: "self-host",
    commandIds: ["clone", "cd", "env", "compose"],
  },
];
```

Inside the component, add `const location = useLocation();` and:

```js
useEffect(() => {
  const id = location.hash.replace(/^#/, "");
  if (!id) return undefined;
  const frame = requestAnimationFrame(() => {
    const target = document.getElementById(id);
    if (!target) return;
    const reduced =
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    target.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  });
  return () => cancelAnimationFrame(frame);
}, [location.hash]);
```

Add `id` and `commandIds` to the two existing `automation` entries (keep their descriptions unchanged):

```js
{
  title: "PR gate",
  id: "pr-gate",
  intentId: "pull-request",
  commandIds: ["gate", "gate-sarif"],
  description:
    "gate-v1 scans changed files only, fails on new critical or high findings, and exports SARIF 2.1.0. Use POST /api/ci/gate from any CI, the GitHub Actions workflow, or the GitHub App check run.",
},
// Local CLI and Secret response unchanged, no id
{
  title: "MCP server",
  id: "mcp",
  intentId: "mcp",
  commandIds: ["mcp-start", "mcp-config"],
  description:
    "The stdio MCP server exposes local scan and fix tools plus project, report, and gate API tools. Test execution is intentionally not exposed over MCP.",
},
```

In the Automation card render, add the anchor and commands:

```jsx
{automation.map((item) => {
  const commands = item.intentId ? commandsFor(item.intentId, item.commandIds) : [];
  return (
    <div
      key={item.title}
      id={item.id}
      className={`scroll-mt-24 rounded-panel bg-[#0e1011] border border-gray-800/80 p-6 ${
        item.id === "mcp" ? "md:col-span-2" : ""
      }`}
    >
      <h3 className="font-display text-lg tracking-tight mb-2">{item.title}</h3>
      <p className="text-gray-400 text-sm leading-relaxed">{item.description}</p>
      {commands.length > 0 ? (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {commands.map((command) => (
            <CodeBlock
              key={command.id}
              label={command.label}
              code={command.code}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
})}
```

Keep the surrounding `automation.map((item) => (` mapping shape valid (the block above replaces the card body).

Add the skip link and main landmark: inside the root `<div>` add

```jsx
<a href="#main-content" className="skip-link">
  Skip to content
</a>
```

before `<header>`, add `<main id="main-content" tabIndex={-1}>` immediately after `</header>`, and close `</main>` immediately before `<motion.footer>`.

Insert `<QuickStartSection />` immediately after the Hero `motion.section` closing tag and before the Categories `motion.section`.

Add the anchor to API Endpoints:

```jsx
<motion.section
  id="ci-gate-api"
  initial={{ opacity: 0, y: 20 }}
  animate={{ opacity: 1, y: 0 }}
  transition={{ duration: 0.4, delay: 0.4 }}
  className="scroll-mt-24 py-12 border-b border-gray-800/60"
>
```

Add this new motion section between Automation and Help (preserve all existing sections):

```jsx
<motion.section
  initial={{ opacity: 0, y: 20 }}
  animate={{ opacity: 1, y: 0 }}
  transition={{ duration: 0.4, delay: 0.48 }}
  className="py-12 border-b border-gray-800/60"
>
  <div className="max-w-6xl mx-auto px-6">
    <h2 className="font-display text-2xl tracking-tight mb-2">Local Workflows</h2>
    <p className="text-gray-500 text-sm mb-6">
      Fixed commands from the Field Manual, repeated here with stable anchors for deep links.
    </p>
    <div className="grid gap-6 lg:grid-cols-2">
      {localWorkflowBlocks.map((block) => {
        const intent = intentById[block.intentId];
        const commands = commandsFor(block.intentId, block.commandIds);
        return (
          <div
            key={block.id}
            id={block.id}
            className="scroll-mt-24 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5"
          >
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
              {intent.label}
            </p>
            <h3 className="mt-2 font-display text-lg tracking-tight text-white">
              {intent.title}
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-gray-500">{intent.role}</p>
            <div className="mt-4 space-y-3">
              {commands.map((command) => (
                <CodeBlock key={command.id} label={command.label} code={command.code} />
              ))}
            </div>
            {block.id === "self-host" ? (
              <div className="mt-3 flex flex-wrap gap-x-4">
                <a
                  href="https://github.com/Sagar4173/ONYX/blob/master/docs/INSTALLATION.md"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[44px] items-center text-xs text-brass-300 hover:underline"
                >
                  Installation guide
                </a>
                <a
                  href="https://github.com/Sagar4173/ONYX/blob/master/deploy/oracle/README.md"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[44px] items-center text-xs text-brass-300 hover:underline"
                >
                  Oracle deployment notes
                </a>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  </div>
</motion.section>
```

- [ ] **Step 5: Run the docs tests, format/lint, commit**

Run: `npx vitest run src/components/marketing/docs/QuickStartSection.test.jsx src/components/marketing/DocumentationPage.test.jsx`
Expected: PASS. Format/lint the four files, then:

```bash
git add frontend/src/components/marketing/docs/QuickStartSection.jsx frontend/src/components/marketing/docs/QuickStartSection.test.jsx frontend/src/components/marketing/DocumentationPage.jsx frontend/src/components/marketing/DocumentationPage.test.jsx
git commit -m "feat: add docs quick start, anchors, and hash scrolling"
```

---

### Task 11: Switchover, legacy cleanup, budgets, browser verification, and rollout

**Files:**
- Replace: `frontend/src/components/marketing/LandingPage.jsx`
- Create: `frontend/src/components/marketing/LandingPage.test.jsx`
- Modify: `frontend/src/components/marketing/landingPageData.js`
- Modify: `frontend/src/components/marketing/landingPageData.test.js`
- Create: `frontend/e2e/aperture.spec.js`
- Delete: `frontend/src/components/marketing/TypeWriter.jsx`
- Delete: `frontend/src/components/marketing/FixSuggestionModal.jsx`
- Delete: `frontend/src/components/marketing/sections/HeroSection.jsx`
- Delete: `frontend/src/components/marketing/sections/FeaturesSection.jsx`
- Delete: `frontend/src/components/marketing/sections/ScannersSection.jsx`
- Delete: `frontend/src/components/marketing/sections/IntegrationsSection.jsx`
- Delete: `frontend/src/components/marketing/sections/WhyOnyxSection.jsx`
- Delete: `frontend/src/components/marketing/sections/ComplianceSection.jsx`
- Delete: `frontend/src/components/marketing/sections/CTASection.jsx`

**Interfaces:**
- `LandingPage()` renders only the approved order inside `<main id="main-content">`: `LandingHero`, `EvidenceFlowSection` (`#lens`), `ProductProofSection` (`#product`), `FieldManualSection` (`#field-manual`), `CoverageSection` (`#coverage`), `PricingSection id="pricing"`, `ClosingCtaSection` (`#start`), `LandingFooter`. It has no rotators, timers, hero stats fetch, or modal state.
- `LandingPage` rewrites approved legacy hashes with `navigate(..., { replace: true })` and then scrolls to the mapped anchor; `#pricing` and known anchors scroll directly; unknown hashes do nothing.
- `landingPageData.js` exports only `scanners`, `pricingPlans`, and `complianceFrameworks`, with no `icon` fields and no heroicons import.

- [ ] **Step 1: Write the failing LandingPage test and update the data test**

Create `LandingPage.test.jsx`:

```jsx
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingPage from "./LandingPage";

const installReducedMotion = () => {
  window.matchMedia = vi.fn((query) => ({
    matches: query.includes("prefers-reduced-motion"),
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
};

beforeEach(() => {
  installReducedMotion();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        total_scans: 0,
        total_vulnerabilities: 0,
        total_users: 0,
        uptime_percentage: 0,
      }),
    })
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("LandingPage", () => {
  it("renders the approved section anchors and public actions", async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={["/"]}>
        <LandingPage />
      </MemoryRouter>
    );
    for (const id of ["top", "lens", "product", "field-manual", "coverage", "pricing", "start"]) {
      expect(document.getElementById(id)).toBeInTheDocument();
    }
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Nothing ships unseen."
    );
    expect(screen.getAllByRole("link", { name: "Create account" })[0]).toHaveAttribute(
      "href",
      "/register"
    );
    expect(screen.getAllByRole("link", { name: "Sign in" })[0]).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("link", { name: "Docs" })[0]).toHaveAttribute("href", "/documentation");
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute(
      "href",
      "#main-content"
    );
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/stats/public", expect.objectContaining({ credentials: "omit" })));
    const signal = fetch.mock.calls[0][1].signal;
    unmount();
    expect(signal.aborted).toBe(true);
  });

  it("rewrites a legacy hash and scrolls to the mapped section", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <MemoryRouter initialEntries={["/#scanners"]}>
        <LandingPage />
      </MemoryRouter>
    );
    await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
    expect(scrollIntoView.mock.instances[0]).toBe(document.getElementById("coverage"));
    expect(scrollIntoView.mock.instances).not.toContain(document.getElementById("scanners"));
  });

  it("ignores unknown hashes", async () => {
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    render(
      <MemoryRouter initialEntries={["/#unknown-anchor"]}>
        <LandingPage />
      </MemoryRouter>
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});
```

Replace `landingPageData.test.js`:

```js
import { describe, expect, it } from "vitest";
import { complianceFrameworks, pricingPlans, scanners } from "./landingPageData";

const BACKEND_SCANNERS = [
  "Semgrep",
  "Bandit",
  "CodeQL",
  "AI App Security",
  "GitLeaks",
  "Detect Secrets",
  "SOPS",
  "Safety",
  "Dependency Governance",
  "Trivy",
  "OWASP ZAP",
  "Nuclei",
  "Checkov",
  "Lynis",
];

const EMOJI = /\p{Extended_Pictographic}/u;

describe("landing page scanner inventory", () => {
  it("lists every scanner the backend orchestrator runs", () => {
    expect(scanners.map((scanner) => scanner.name)).toEqual(BACKEND_SCANNERS);
  });

  it("uses unique scanner names and known categories", () => {
    const names = scanners.map((scanner) => scanner.name);
    expect(new Set(names).size).toBe(names.length);
    expect(new Set(scanners.map((scanner) => scanner.category))).toEqual(
      new Set(["SAST", "Secrets", "SCA", "DAST", "Container", "IaC"])
    );
  });

  it("removes emoji icon metadata and keeps factual descriptions", () => {
    expect(scanners.every((scanner) => !("icon" in scanner))).toBe(true);
    expect(scanners.every((scanner) => scanner.description && scanner.what)).toBe(true);
    expect(JSON.stringify(scanners)).not.toMatch(EMOJI);
  });
});

describe("landing page public data", () => {
  it("offers honest free pricing tiers with no paid plans or trials", () => {
    expect(pricingPlans.map((plan) => plan.name)).toEqual(["Hosted", "Self-hosted", "Source"]);
    expect(pricingPlans.every((plan) => plan.price === "$0")).toBe(true);
    expect(pricingPlans.every((plan) => plan.action && plan.features.length > 0)).toBe(true);
    expect(JSON.stringify(pricingPlans)).not.toMatch(
      /\$29|Start Free Trial|Contact Sales|SLA guarantee/i
    );
  });

  it("lists the ten mapped frameworks without emoji metadata", () => {
    expect(complianceFrameworks.map((framework) => framework.name)).toEqual([
      "OWASP Top 10",
      "SOC 2",
      "PCI-DSS",
      "HIPAA",
      "GDPR",
      "ISO 27001",
      "NIST CSF",
      "NIST",
      "SOX",
      "CIS",
    ]);
    expect(complianceFrameworks.every((framework) => !("icon" in framework))).toBe(true);
  });
});
```

- [ ] **Step 2: Run the tests to verify failure**

Run: `npx vitest run src/components/marketing/LandingPage.test.jsx src/components/marketing/landingPageData.test.js`
Expected: FAIL — current `LandingPage` still renders legacy sections and data still exports unused values with emoji icons.

- [ ] **Step 3: Replace `LandingPage.jsx`**

```jsx
import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { mapLegacyHash } from "./landingContent";
import LandingNavbar from "./sections/LandingNavbar";
import LandingHero from "./sections/LandingHero";
import EvidenceFlowSection from "./sections/EvidenceFlowSection";
import ProductProofSection from "./sections/ProductProofSection";
import FieldManualSection from "./sections/FieldManualSection";
import CoverageSection from "./sections/CoverageSection";
import PricingSection from "./sections/PricingSection";
import ClosingCtaSection from "./sections/ClosingCtaSection";
import LandingFooter from "./sections/LandingFooter";

const KNOWN_ANCHORS = new Set([
  "top",
  "lens",
  "product",
  "field-manual",
  "coverage",
  "pricing",
  "start",
]);

const LandingPage = () => {
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    const raw = location.hash.replace(/^#/, "");
    if (!raw) return undefined;

    const mapped = mapLegacyHash(raw);
    if (mapped) {
      navigate(
        { pathname: location.pathname, search: location.search, hash: `#${mapped}` },
        { replace: true }
      );
      return undefined;
    }

    if (!KNOWN_ANCHORS.has(raw)) return undefined;

    const frame = requestAnimationFrame(() => {
      const target = document.getElementById(raw);
      if (!target) return;
      const reduced =
        window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      target.scrollIntoView({
        behavior: reduced ? "auto" : "smooth",
        block: "start",
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [location.hash, location.pathname, location.search, navigate]);

  return (
    <div className="min-h-screen overflow-x-clip bg-[var(--onyx-canvas)] text-[var(--onyx-bone)]">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <LandingNavbar />
      <main id="main-content" tabIndex={-1}>
        <LandingHero />
        <EvidenceFlowSection />
        <ProductProofSection />
        <FieldManualSection />
        <CoverageSection />
        <PricingSection id="pricing" />
        <ClosingCtaSection />
      </main>
      <LandingFooter />
    </div>
  );
};

export default LandingPage;
```

- [ ] **Step 4: Trim `landingPageData.js`**

Modify the existing file in place:

1. Delete the entire `@heroicons/react/24/outline` import block.
2. Delete the `features`, `securityMetrics`, `platformHighlights`, and `fixSuggestions` exports entirely.
3. Keep `pricingPlans` unchanged.
4. In every `scanners` entry remove only the `icon` key (keep `name`, `category`, `description`, `what`). Verify all 14 names remain in the existing order.
5. Replace `complianceFrameworks` with the same 10 names without `icon`:

```js
export const complianceFrameworks = [
  { name: "OWASP Top 10" },
  { name: "SOC 2" },
  { name: "PCI-DSS" },
  { name: "HIPAA" },
  { name: "GDPR" },
  { name: "ISO 27001" },
  { name: "NIST CSF" },
  { name: "NIST" },
  { name: "SOX" },
  { name: "CIS" },
];
```

The final module exports exactly:

```js
export const scanners = [/* 14 entries, no icon key */];
export const pricingPlans = [/* unchanged */];
export const complianceFrameworks = [/* 10 entries without icon */];
```

- [ ] **Step 5: Verify no remaining imports, then delete superseded files**

Run from repository root:

```bash
rg -n "TypeWriter|FixSuggestionModal|HeroSection|FeaturesSection|ScannersSection|IntegrationsSection|WhyOnyxSection|ComplianceSection|CTASection|fixSuggestions|securityMetrics|platformHighlights" frontend/src
```

Expected: no matches (`landingPageData.test.js` was replaced in Step 1; `AboutPage.jsx` still legitimately imports only `complianceFrameworks` and `scanners`). Then delete:

```bash
git rm frontend/src/components/marketing/TypeWriter.jsx frontend/src/components/marketing/FixSuggestionModal.jsx frontend/src/components/marketing/sections/HeroSection.jsx frontend/src/components/marketing/sections/FeaturesSection.jsx frontend/src/components/marketing/sections/ScannersSection.jsx frontend/src/components/marketing/sections/IntegrationsSection.jsx frontend/src/components/marketing/sections/WhyOnyxSection.jsx frontend/src/components/marketing/sections/ComplianceSection.jsx frontend/src/components/marketing/sections/CTASection.jsx
```

- [ ] **Step 6: Run strict target test set, format/lint, commit switchover**

Run from `frontend/`:

```bash
npx vitest run src/components/marketing/LandingPage.test.jsx src/components/marketing/landingPageData.test.js src/components/marketing/sections/FieldManualSection.test.jsx src/components/marketing/DocumentationPage.test.jsx src/components/marketing/paletteContrast.test.js
```

Expected: PASS. Format/lint the changed frontend files (`npx prettier --write ...`, `npx eslint ...`), inspect `git status` to ensure the four alert files are untracked and not staged, then:

```bash
git add frontend/src/components/marketing/LandingPage.jsx frontend/src/components/marketing/LandingPage.test.jsx frontend/src/components/marketing/landingPageData.js frontend/src/components/marketing/landingPageData.test.js
git commit -m "feat: switch landing to the aperture public experience"
```

- [ ] **Step 7: Add browser regression spec**

Create `frontend/e2e/aperture.spec.js`:

```js
import { expect, test } from "@playwright/test";

const statsPayload = {
  total_scans: 0,
  total_vulnerabilities: 0,
  total_users: 0,
  uptime_percentage: 0,
};

test.beforeEach(async ({ page }) => {
  await page.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
});

test("desktop landing shows anchors, field manual tabs, and docs deep link", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Nothing ships unseen.");
  await expect(page.locator('img[fetchpriority="high"]')).toBeVisible();
  for (const id of ["lens", "product", "field-manual", "coverage", "pricing", "start"]) {
    await expect(page.locator(`#${id}`)).toHaveCount(1);
  }
  await page.getByRole("tab", { name: "In my CI" }).click();
  await expect(page.getByText(/\/api\/ci\/gate/).first()).toBeVisible();
  await page.goto("/documentation#local-scan");
  await expect(page.locator("#local-scan")).toBeInViewport();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("ONYX Documentation");
});

test("mobile renders stills without stage controls", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Nothing ships unseen.");
  await expect(page.getByRole("button", { name: /01 Signal/ })).toHaveCount(0);
  await expect(page.locator("#lens img")).toHaveCount(4);
});

test("reduced motion never requests the live aperture scene", async ({ browser }) => {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  const sceneRequests = [];
  page.on("request", (request) => {
    if (request.url().includes("apertureScene")) sceneRequests.push(request.url());
  });
  await page.route("**/api/stats/public", (route) => route.fulfill({ json: statsPayload }));
  await page.goto("/");
  await expect(page.locator("#lens img")).toHaveCount(4);
  await page.waitForTimeout(500);
  expect(sceneRequests).toEqual([]);
  await context.close();
});
```

- [ ] **Step 8: Full automated verification**

Run from `frontend/` in this order and record results:

```bash
npm test -- --reporter=dot
npm run lint
npm run format:check
npm run build
npm audit --omit=dev
```

Expected:
- All Vitest files pass; baseline 603 tests plus the new tests, no failures.
- ESLint 0 errors.
- Prettier check passes (run `npx prettier --write` on all changed frontend files first if needed).
- Production build succeeds. Record chunk sizes from the build output:
  - compare initial landing route JS+CSS gzip against baseline `36,318 B` marketing chunk and `22,758 B` CSS; increase must be ≤ 20 KB gzip;
  - locate the lazy aperture chunk containing Three.js and confirm ≤ 220 KB gzip;
  - confirm no `three` symbol exists in the initial index/marketing entry chunks.
- `npm audit --omit=dev` reports 0 vulnerabilities.

Asset budget check:

```bash
node -e "const fs=require('fs');const p='src/assets/marketing/aperture';let t=0;for(const f of fs.readdirSync(p)){const n=fs.statSync(p+'/'+f).size;t+=n;console.log(f,n)}console.log('TOTAL',t)"
```

Expected: `hero-poster.webp` ≤ 122880 B, each of `signal.webp`, `scan.webp`, `evidence.webp`, `gate.webp` ≤ 112640 B, total ≤ 573440 B.

- [ ] **Step 9: Browser, accessibility, visual, and performance verification**

Run from `frontend/` with the production build served locally (`npx vite preview --port 4173 --strictPort`) or dev server:

```bash
npx playwright test e2e/aperture.spec.js
```

Expected: all three browser tests pass. Then run a local Playwright script (write it under `frontend/scripts/` or a temporary directory outside git) to verify and capture:
- Viewports 1440×900, 1280×720, 1024×768, 768×1024, 390×844, 320×568 and 200% zoom spot-check: no horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`).
- Qualifying desktop: WebGL canvas exists in the sticky stage and a non-blank pixel sample from `canvas.toDataURL()` differs from a blank frame; scrolling through `#lens` changes `aria-current="step"` only at act boundaries; the aperture scene request appears at most once.
- Forced WebGL failure (`page.addInitScript` overriding `HTMLCanvasElement.prototype.getContext` to return null for `webgl2`) and forced lazy import failure (`page.route("**/apertureScene*", route => route.abort())`): stills render, all four acts readable, one console warning, no retry requests.
- Field Manual keyboard traversal with `Tab`/Arrow keys; clipboard success via `context.grantPermissions(["clipboard-read","clipboard-write"])` and failure via permission denial; docs deep link `/documentation#local-scan`; in-app footer Docs → field manual link; mobile menu open/Escape/focus restore.
- Screen-reader smoke via accessibility snapshot: one H1, sections have accessible names, buttons/links named.
- Capture and inspect full-page screenshots at 1440×900 and 390×844 for hero, lens, product proof, field manual, coverage, pricing, CTA, footer. Fix any clipping, overlap, contrast, or balance defects and re-run tests before committing.
- Lab performance on the production build via Playwright CDP or `PerformanceObserver`: report measured LCP (desktop target ≤ 2.0 s, emulated mobile Fast 3G/4× CPU target ≤ 2.5 s), CLS (≤ 0.05), and a scripted interaction latency/INP-style measurement (≤ 200 ms), plus actual total transferred bytes and request list. Record the tool and throttling used; anything not measurable locally must be reported as unverified rather than assumed.

If any budget is exceeded: simplify scene geometry/materials or reduce still quality first; if still over, ship the still-scroll stacked presentation for the Evidence Flow rather than exceed the budget.

- [ ] **Step 10: Commit, push, and verify live deployment**

Before commit/push, inspect `git status` and `git diff --stat` to confirm:
- only intended frontend files, new assets/scripts, and `docs/superpowers/plans/2026-12-21-onyx-aperture-public-experience.md` are included;
- the four alert files remain untracked and unstaged;
- `docs/superpowers/specs/2026-12-18-source-first-project-setup-design.md` and `docs/superpowers/specs/2026-12-21-onyx-aperture-public-experience-design.md` are unchanged.

Commit browser test, plan, and any visual/verification fixes:

```bash
git add frontend/e2e/aperture.spec.js docs/superpowers/plans/2026-12-21-onyx-aperture-public-experience.md
git commit -m "test: verify aperture public experience in the browser"
git status
git log --oneline -6
```

Push directly to `master`:

```bash
git push origin master
```

Then monitor CI and Oracle auto-deploy until `https://onyx.ajuna.website/health` reports the pushed HEAD commit and `healthy`. Load the live site over HTTPS with Playwright and verify:
- `/` returns 200, no console errors, all local assets 200, hero poster loads, Field Manual tabs and copy work, mobile layout renders;
- `/documentation#local-scan` and `/docs` load and scroll, existing API reference text still renders;
- nav links, Sign in, Create account, and docs links behave as before;
- live qualifying desktop mounts the aperture canvas and renders visible pixels.

Report measured chunk/image sizes, test counts, lint/format/build/audit results, browser checks, lab LCP/CLS/interaction measurements with methodology, live `/health` HEAD, and anything not verified (physical low-end devices, mobile GPU behavior) plainly.

<!-- PLAN-END -->
