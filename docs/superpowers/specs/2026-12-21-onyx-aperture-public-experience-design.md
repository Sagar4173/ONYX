# ONYX Public Experience Redesign — "The Aperture" — Design Spec

**Date:** 2026-12-21

**Status:** Approved — 2026-12-21

## Problem

The public ONYX site at `https://onyx.ajuna.website` works, but it reads as a
conventional dark SaaS template rather than the product it represents:

- The hero rotates words every few seconds, leads with live counters that often
  render as `—` when the public instance has little activity, and has no single
  visual idea a visitor remembers.
- The page is a sequence of standard cards: feature carousel, scanner cards
  with emoji icons, a highlight rotator, pricing cards, and a closing CTA. Two
  perpetual `setInterval` rotators create motion without meaning, and some
  surfaces drift from the Obsidian & Brass foundation (radial gradients,
  repeated rounded cards, emoji glyphs).
- The product itself is invisible. Nothing shows the source-first New Project
  flow, GitHub connection states, finding evidence, PR gate result, or audit
  trail that the authenticated app now provides.
- The local CLI and MCP workflow is effectively hidden inside documentation.
  A visitor asking "what command do I run, and on what workflow?" has no
  answer on the landing page, and `DocumentationPage` opens with account and
  curl steps rather than intent-based quick starts.
- Honesty is present in places (framework mappings note that they are not a
  certification), but scanner availability, optional binaries, and fail-closed
  limits are not surfaced as part of the story.

The public site is the first product surface a visitor sees. It should set the
standard the rest of ONYX is measured against.

## Goals

- Give the public site one ownable, memorable identity: **ONYX — The
  Aperture**, an instrument-grade obsidian-and-brass lens whose aperture opens,
  focuses, and seals as the visitor moves through proof of how ONYX works.
- Replace the conventional section stack with a coherent editorial page:
  promise, evidence flow, real product proof, copyable command studio, honest
  coverage and limits, pricing, closing CTA, refined footer.
- Answer "what command do I run?" above the fold (copyable local scan command)
  and in a dedicated six-intent **Field Manual** that covers before-push,
  pull-request, any-CI, local fix, AI agent (MCP), and self-host paths using
  only commands and behavior that already exist in this repository.
- Upgrade `DocumentationPage` with an intent-based Quick Start that shares the
  same command data and deep-link anchors as the Field Manual.
- Use the existing Obsidian & Brass tokens and Instrument Serif / Instrument
  Sans / JetBrains Mono trio, extending them with a deliberate paper-band
  palette rather than replacing the brand.
- Keep the experience fast, accessible, and honest: one lazy-loaded WebGL
  moment on qualifying desktops, designed static states everywhere else, no
  scroll hijacking, no fake proof, no hidden limits.
- Preserve public routes, auth behavior, existing API contracts, and all
  existing tests and documentation content not explicitly restyled here.

## Non-Goals

- No backend, API, database, CLI, MCP, GitHub OAuth, GitHub App, webhook, Jira,
  scanner, or deployment changes. The site only describes existing behavior.
- No redesign of the authenticated application (dashboard, projects, findings,
  reports, settings, analytics). Applying this language to the app is Phase 2
  and needs its own spec.
- No new scanner integrations, provider integrations, paid plans, billing, or
  trials. No CLI packaging or single-command installer.
- No CMS, i18n framework, A/B testing, analytics/tracking scripts, cookie
  banners, third-party widgets, remote fonts, or remote images.
- No audio, autoplay video, intro loader, smooth-scroll library, scroll
  hijacking, cursor replacement, or full-site 3D.
- No invented customers, logos, testimonials, quotes, certifications, uptime
  or usage figures, or "trusted by" claims.
- No removal or rewrite of existing API reference content on
  `DocumentationPage`. The page gains the Quick Start at the top, stable
  anchors, consistent styling, and short anchored sections only where an
  intent anchor has no existing coverage.
- No redesign of About, Status, legal pages, or the auth screens (`/login`,
  `/register`); they keep their existing structure and behavior.

## 1. Direction and Visual System

### 1.1 Reference-informed principles

The direction combines the strongest verified patterns from current
best-in-class sites, without copying any one of them:

| Reference | What ONYX adopts | What ONYX avoids |
|---|---|---|
| Linear | Real product surfaces as the proof; dark restraint; tight copy | Generic dark SaaS grids and cliff-edge "AI" hero copy |
| Raycast | One unmistakable hero visual object and short sections | Neon streak clichés and download-page density |
| Stripe | Docs and copyable snippets treated as part of the brand | Long, dense enterprise heroes |
| Vercel | Monochrome confidence; page performance is part of the pitch | Monotony and feature-less minimalism |
| Socket | Security output shown directly in the hero/story | Purple gradient glitz |
| Wiz | One organizing idea carried through the whole site | Conventional enterprise illustration style |
| Teenage Engineering / Nothing | Industrial-design artifact, visible grids, technical labels, material honesty | Catalog quirkiness and novelty for its own sake |
| Active Theory / Lusion / Igloo / Inkwell | A single controlled cinematic scroll moment with craft | Whole-site WebGL, forced scroll sequences, heavy loaders |
| Snyk / Semgrep / Sentry | Developer-first try-before-sales, plain engineering voice | Gated "request a demo" funnels |

Design rules that follow:

1. One signature idea, not many effects: the aperture lens.
2. Product truth over illustration: plates show real schemas, fields, flows,
   and limits. Every plate is labelled as an illustrative product view.
3. Editorial rhythm: mostly obsidian; one deliberate bone-paper band; generous
   whitespace; no repeated card grid from top to bottom.
4. No emoji icons in the UI. Use mono index labels, category codes, hairline
   rules, and geometric marks.
5. If a visual element does not communicate capability, evidence, or action,
   remove it.

### 1.2 Palette and contrast tokens

Existing Obsidian & Brass tokens in `frontend/src/index.css` stay unchanged:

- `--onyx-canvas: #0b0c0d`, `--onyx-surface: #111314`,
  `--onyx-raised: #17191a`
- `--onyx-bone: #f4f1ea`, `--onyx-fog: #a8a59c`, `--onyx-mute: #74716a`
- `--onyx-brass: #d3a747`, `--onyx-jade: #5daf78`, `--onyx-crimson: #d06f66`
- Hairline tokens `--onyx-line`, `--onyx-line-strong`

Add a scoped paper-manual token set for the Field Manual band and the docs
Quick Start only:

| Token | Value | Use |
|---|---|---|
| `--onyx-paper` | `#ece7dc` | Paper band background |
| `--onyx-paper-raised` | `#f4f0e7` | Paper inset surfaces |
| `--onyx-ink` | `#141413` | Primary text on paper |
| `--onyx-ink-muted` | `#55514a` | Secondary text on paper |
| `--onyx-ink-line` | `rgba(20, 20, 19, 0.14)` | Hairlines on paper |
| `--onyx-brass-ink` | `#6f5015` | Brass-accent labels on paper (text only) |
| `--onyx-paper-jade` | `#2f6b45` | Positive status text on paper |
| `--onyx-paper-crimson` | `#9c3c34` | Negative status text on paper |

Rules:

- Body-size text on paper uses `--onyx-ink`; secondary text uses
  `--onyx-ink-muted`; tiny labels may use `--onyx-brass-ink`. `--onyx-brass`
  itself is never used for text on paper.
- On dark surfaces, body text and small labels use `--onyx-bone`, `--onyx-fog`,
  or `--onyx-brass`. `--onyx-mute` measures below 4.5:1 on canvas and is
  limited to large text and non-essential marks (3:1), never body copy or
  small labels.
- Severity colors (crimson, amber/brass, jade) appear inside findings, scanner
  states, and gate verdicts only; they are never page decoration.
- A unit test computes WCAG 2.1 contrast for the declared text/background pairs
  (including paper and dark pairings) and asserts at least 4.5:1 for
  body/label pairs and 3:1 for large display text and non-text UI marks.

### 1.3 Typography, grid, and material language

- Display: `Instrument Serif` (`font-display`), headlines set tight
  (`line-height` 0.92–1.0), using roman with one italic emphasis word. Hero
  headline scales `clamp(3.25rem, 7.5vw, 7.25rem)`; section headlines
  `clamp(2.25rem, 4.5vw, 4rem)`.
- Body: `Instrument Sans Variable`, 15–18px, max 62ch measure, color
  `--onyx-fog` on dark and `--onyx-ink-muted` on paper.
- Labels and data: `JetBrains Mono Variable`, 10–12px, uppercase, tracking
  0.14–0.18em for labels; tabular numerals for indices, SHAs, and counts.
- Layout: 12-column mental grid, max width 1320px, gutters 24px mobile / 40px
  desktop. Hairline rules and section indices (`01`, `02`, …) anchor each
  band.
- Material language: engraved tick marks, calibration rules, registration
  corners, and spec-sheet rows. Panels keep the existing 10–14px radii; the
  Field Manual uses sharper inset sheets and dotted leaders to read as a
  printed instrument manual. No glass blur, glow rings, mesh gradients, or
  decorative shimmer.
- Product plates are composed with the same tokens and typography as the
  actual app, showing realistic field names and states. Each section carrying
  plates includes the microcopy "Illustrative product views · sample data".

### 1.4 Motion

- DOM motion uses existing `framer-motion`: 150–400ms ease-out reveals, small
  staggers (40–60ms), underline/arrow micro-interactions. No springs with
  bounce, no looping decorative animation, and no auto-rotating carousels or
  timers. The existing 5s/6s rotators are removed.
- The only continuous scroll-linked visual is the aperture scene on qualifying
  desktop viewports (Section 3). Scroll remains native; the stage is sticky.
- `MotionConfig reducedMotion="user"` remains at the app root, and the new
  components additionally branch on `prefers-reduced-motion` for the scene and
  the scroll-linked stage so no meaning depends on motion.

### 1.5 Copy and honesty rules

- Voice: short declaratives, concrete nouns, active verbs, no superlatives.
  Headline copy uses at most one italic emphasis per heading.
- Every capability statement must trace to code or living docs. Prefer exact
  mechanics ("hashed, scoped API tokens with optional IP allowlist") over
  adjectives ("military-grade").
- Framework text always states that mappings are reporting aids, not
  certifications, audits, or compliance guarantees.
- Scanner coverage states that missing binaries are skipped, and that if no
  scanner is available the scan records an error.
- AI features are described as optional and provider-configured, with
  deterministic risk/security scores in code and fallback narrative when no
  provider is available. No autonomous-remediation claims.
- GitHub OAuth copy states the connection is optional, read-only in how ONYX
  uses it, and that manual URL/token entry remains when it is not configured.
- The public page never claims real-time uptime or usage beyond the values
  returned by the existing `/api/stats/public` endpoint, and renders `—` when a
  value is unavailable or zero.

## 2. Page Architecture and Content

Routes and auth behavior are unchanged:

- Unauthenticated `/` and `/landing` render the revised `LandingPage`.
- Unauthenticated `/documentation` and `/docs` render the revised
  `DocumentationPage`; its `ONYX Documentation` heading remains so existing
  behavior and tests stay valid.
- Authenticated visitors continue to be redirected to the authenticated app by
  the existing `App` / `AuthRoutingHandler` flow.
- All public links stay within existing routes (`/register`, `/login`,
  `/documentation`, `/documentation#<anchor>`, `/about`, `/status`, `/terms`,
  `/privacy`, `/legal`, `/contact`) or the canonical GitHub repository
  `https://github.com/Sagar4173/ONYX` with `target="_blank"` and
  `rel="noopener noreferrer"`.

Section order and anchors:

| # | Section | Anchor | Purpose |
|---|---|---|---|
| 01 | Navigation | fixed | Reach every band + sign in/start |
| 02 | Hero + aperture | `#top` | Promise, two CTAs, local command chip |
| 03 | Evidence Flow | `#lens` | The aperture story in four acts |
| 04 | Product proof | `#product` | Four real product plates |
| 05 | Field Manual (paper) | `#field-manual` | Six copyable workflows |
| 06 | Coverage & limits | `#coverage` | Scanner matrix, mappings, live aggregate |
| 07 | Pricing | `#pricing` | Honest $0 hosted/self-host/source |
| 08 | Closing CTA | `#start` | Final action |
| 09 | Footer | — | Product, resources, legal, GitHub |

Legacy hash compatibility: on mount, `LandingPage` rewrites old hashes to the
new anchors before scrolling: `#features` → `#product`, `#scanners` →
`#coverage`, `#integrations` → `#product`, `#why-onyx` → `#coverage`,
`#contact` → `#start`; `#pricing` is unchanged. Unknown hashes are ignored.

### 2.1 Navigation (`LandingNavbar`)

- Fixed top bar, 64–72px tall. Transparent over the hero until 24px of scroll,
  then `--onyx-canvas` at 95% opacity with a bottom hairline. Scroll listener
  is passive and updates only a boolean "scrolled" state (no per-frame React
  renders).
- Left: existing `OnyxLockup` link to `/`.
- Center/right links (desktop): The Lens (`#lens`), Product (`#product`), Field
  Manual (`#field-manual`), Coverage (`#coverage`), Docs (`/documentation`).
- Actions: "Sign in" → `/login` (text button) and "Create account" →
  `/register` (solid bone button). Buttons meet 44px minimum height.
- Mobile: menu button with `aria-expanded` and `aria-controls`; the opened panel
  lists the same links plus Sign in/Create account, uses a visible focus ring,
  closes on link selection and on `Escape`, and returns focus to the trigger.
  Panel is scrollable and never causes horizontal overflow at 320px.

### 2.2 Hero + aperture (`LandingHero`)

- Eyebrow: `ONYX / SECURITY INTELLIGENCE`.
- H1: "Nothing ships *unseen*." ("unseen" in italic serif; no typewriter or
  rotating words).
- Subhead: "ONYX scans your source, proves every finding with its evidence, and
  gates the pull request before it merges."
- Actions: primary "Create account" → `/register`; secondary "Run ONYX locally"
  → scroll to `#field-manual`.
- Command chip directly under/beside the actions:
  - code: `python -m cli.onyx scan --path .`
  - copy button with accessible label and live "Copied" confirmation.
  - microcopy: "From backend/ · no API token".
  - a small link "How it runs →" targeting `#field-manual`.
- Hero fact rail (hairline-divided, not cards): `14 scanner integrations` ·
  `gate-v1 · changed files only` · `SARIF 2.1.0 export` · `Self-hostable`.
  These are static product facts, not live counters.
- Layout: at ≥1024px, two columns — copy on the left (55%), aperture poster on
  the right (45%) inside a hairline instrument frame with corner ticks and a
  mono plate label `ONYX / APERTURE / 001`. Below 1024px, copy stacks above
  the poster. The poster box has a fixed `aspect-ratio: 1 / 1` at every width
  to prevent layout shift. The hero shows the committed hero poster (a still
  from the same scene), not the WebGL canvas, so first paint stays fast and
  stable; the live instrument belongs to the Evidence Flow.
- No live stats fetch in the hero, no rotating headline, no scroll cue animation
  loop; a static labelled scroll hint may link to `#lens`.

### 2.3 Evidence Flow — The Aperture (`EvidenceFlowSection`)

- Section intro: eyebrow `THE APERTURE`; H2 "From raw code to sealed
  evidence."; one-line intro: "Follow one change from source to a gated merge."
- Four acts, each with a title, two sentences of copy, and a small product
  plate. Each plate is an illustrative product view with sample data.

| Act | Stage label | Title | Copy intent | Product plate |
|---|---|---|---|---|
| 01 | SIGNAL | "Start with the source." | Point ONYX at a repository and branch. Connect GitHub read-only for private repositories, or supply a token only when the host requires one. | Source step: repository URL, branch, visibility, connected read-only badge, category suggestion |
| 02 | SCAN | "Fourteen integrations. One schema." | SAST, secrets, SCA, DAST, container, and IaC checks run in parallel. Missing binaries are reported as skipped, never silently replaced. | Scan progress rows with scanner names, running/skipped/completed states |
| 03 | EVIDENCE | "A finding keeps its receipt." | Scanner, rule, file and line, and CWE context stay attached to each finding. Human secret-response updates record the owner, evidence notes, and an audit event whose hash can be verified. | Finding detail: `scanner`, `rule_id`, `file_path:line`, `severity`, `cwe_id`, plus a compact audit row marked as sample data |
| 04 | GATE | "Only changed code can block a merge." | `gate-v1` scans changed files, fails new critical and high findings by default, and exports SARIF 2.1.0. Validated local fixes are proposed, re-scanned, and restored if verification fails. | Gate verdict: passed/failed, changed files, new by severity, SARIF export, `gate-v1` label |

- Desktop interaction (width ≥ 1024px, height ≥ 600px, motion allowed):
  a tall section (four stage heights, e.g. `400vh` total with a sticky
  `100vh` stage) pins the aperture and narrative together. Scroll progress
  across the section selects the act; the copy column cross-fades between acts
  and a vertical four-tick progress rail marks position. Native scrolling is
  never intercepted.
- Stage controls: four numbered buttons (`01 Signal` … `04 Gate`) under the
  copy column. They are real buttons in a list, `aria-current="step"` marks the
  active act, and activating one scrolls the window to that act's scroll
  position (or immediately selects the act in stacked mode). Keyboard focus is
  preserved; no automatic focus changes on scroll.
- Every act's full text is present in the DOM at all times (opacity/transform
  only for inactive acts, not `display: none` or `aria-hidden` on content) so
  screen readers and search engines read the complete story in order. Acts
  contain no focusable elements; the stage buttons are the only interactive
  controls, so visually inactive copy cannot trap keyboard focus.
- When the sticky mode does not apply (width < 1024px, height < 600px,
  reduced motion, or missing WebGL), acts render as four stacked editorial
  blocks, each with its static aperture still and product plate. No stage
  buttons are needed in this mode.
- A monospace plate caption notes the active state, e.g.
  `APERTURE / SIGNAL`, and updates only at act boundaries.

### 2.4 Product proof (`ProductProofSection`)

- Header: eyebrow `INSIDE ONYX`; H2 "Built like an instrument."; intro: "Real
  product surfaces, not concept screens."; microcopy "Illustrative product
  views · sample data".
- Four plates in an alternating editorial layout (image-like plate and copy
  side by side; stacked on mobile). Each plate uses the section's mono index
  and a title:
  1. **Source first** — "Point ONYX at a repository." Copy covers `/projects/new`
     (source-first setup), repository URL/branch/visibility, optional GitHub
     OAuth with a searchable connected-repository picker for private repos,
     manual token only when needed, and deterministic category suggestion
     (custom categories allowed). Plate: `Repository`, `Branch`, `Visibility`,
     `GitHub connection` states, `Category` suggestion.
  2. **Evidence attached** — "A finding is more than a line number." Copy
     covers scanner, rule, location, CWE, compliance mappings, the secret
     response workflow (five states, owner, evidence notes, timeline),
     hash-verifiable audit events, and the explicit rule that ONYX never
     validates, rotates, or revokes a credential. Plate: finding detail plus a
     small audit event block with abbreviated hash marked as sample data.
  3. **Gate that fits the workflow** — "A verdict where the work happens."
     Copy covers `gate-v1` as a GitHub App check run, a GitHub Actions step,
     or the gate API; changed files only; default fail-on-new critical/high;
     SARIF 2.1.0 export; validated local fixes with `onyx fix` and hosted
     approval-gated auto-fix. Plate: gate verdict card with policy and
     summary fields (`changed_files`, `new_by_severity`, `gate_id`, `status`).
  4. **Safe defaults, honest limits** — "Security we can defend." Copy covers
     hashed, scoped API tokens with optional IP allowlist; stored credentials
     encrypted at rest (matching the backend `enc:v1` format handling);
     SSRF-validated Jira URLs; scoped
     read-only GitHub OAuth use; optional AI narrative with deterministic
     scores in code and graceful fallback; documented limits rather than
     claims of certification. Plate: compact four-row "mechanics" spec sheet
     (no decorative icons).
- Each plate is static DOM/CSS, not an embedded live API call or iframe. Copy
  must be checked against `ProjectSetupForm`, finding/secret-response/audit
  code, and `docs/CI_GATE.md` during implementation.

### 2.5 Field Manual (`FieldManualSection`, paper band)

The Field Manual is the page's editorial counterpoint: a warm bone-paper
`--onyx-paper` band with ink typography, registration marks, dotted leader
lines, and dark obsidian command insets. It is the only light band on the
page and appears once.

- Header: eyebrow `FIELD MANUAL / EDITION 01`; H2 "Run ONYX anywhere.";
  intro: "Six paths from a local checkout to a gated merge. Every command is
  copyable."
- Layout: desktop two columns — a left vertical intent index (six rows with
  mono numbers, title, and a one-line role) and a right intent sheet showing
  the selected path. On mobile the index becomes a two-column grid of intent
  buttons above the active sheet. Implementation uses the ARIA tabs pattern:
  `role="tablist"`/`role="tab"` with roving `tabindex`, `aria-selected`,
  `aria-controls`, and panels with `role="tabpanel"` and `aria-labelledby`;
  Arrow keys, Home, and End move between intents.
- Each intent sheet contains: title, two-sentence description, prerequisite
  list, one or more copyable command blocks (each with its own copy button),
  expected outcome/exit codes, and a "Read the reference →" link to the
  matching `DocumentationPage` anchor.
- Shared data source: `fieldManualData.js` exports the six intents. Both the
  landing Field Manual and the documentation Quick Start import it. Commands
  are fixed strings; no user or API data is interpolated. Copy buttons copy
  only these fixed strings.

Intent content (verified against `docs/CI_GATE.md`, `docs/INSTALLATION.md`, and
the CLI parser in `backend/cli/onyx.py` on 2026-12-21):

| Intent id / label | Title | Commands | Prerequisites & outcome | Docs anchor |
|---|---|---|---|---|
| `before-push` / Before I push | "Scan before you push." | `python -m cli.onyx scan --path .`<br>`python -m cli.onyx scan --path . --staged`<br>`python -m cli.onyx hooks install --path .` | Run from the ONYX `backend/` directory with its Python environment, backend dependencies, and scanner binaries on `PATH`. No API token. Scans reflect the working tree, so commit or stash unrelated changes first. Exit `0` passed, `1` blocking findings (default `critical,high`), `2` scan or input error. Missing binaries are skipped; if none are available the scan exits `2` unless `--allow-scan-errors` is passed. The pre-push hook embeds the backend and interpreter paths. | `#local-scan`, `#pre-push-hook` |
| `pull-request` / On every PR | "Gate every pull request." | `python -m cli.onyx gate --repository "$BASE_REPO" --head-repository "$HEAD_REPO" --base-sha "$BASE_SHA" --head-sha "$HEAD_SHA"`<br>Optional SARIF: add `--sarif onyx.sarif` | Run from `backend/` in CI with `ONYX_API_URL` and `ONYX_API_TOKEN` (`write:gate`). Workflows check out a pinned ONYX ref. GitHub App check runs are the no-workflow alternative. Exit `0` passed, `1` failed, `2` scan/network/auth/input error. | `#pr-gate` |
| `ci-pipeline` / In my CI | "Call the gate from any CI." | `curl -X POST "$ONYX_API_URL/api/ci/gate" -H "Authorization: Bearer $ONYX_API_TOKEN" -H "Content-Type: application/json" -d '{"repository_url":"https://github.com/acme/app","base_sha":"<base-sha>","head_sha":"<head-sha>"}'`<br>`curl "$ONYX_API_URL/api/ci/gate/$GATE_ID" -H "Authorization: Bearer $ONYX_API_TOKEN"`<br>`curl "$ONYX_API_URL/api/ci/gate/$GATE_ID/sarif" -H "Authorization: Bearer $ONYX_API_TOKEN" -o onyx.sarif` | Needs `write:gate` to create a run; reads accept `read:gate` or `write:gate`. `202` creates/resets a run, `200` reuses an existing run; poll the `gate_id`; SARIF is `application/sarif+json` and returns `409` until the run is terminal. Replace `<base-sha>`/`<head-sha>` with real SHAs. | `#ci-gate-api` |
| `local-fix` / Fix locally | "Propose a fix. Prove it. Then write." | `python -m cli.onyx fix --path . --rule-id B101 --file app.py`<br>`python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply`<br>`python -m cli.onyx fix --path . --rule-id B101 --file app.py --apply --run-tests` | Needs backend environment and a configured AI provider (provider keys in `backend/.env`, or Ollama via `AI_PROVIDER=ollama`). The finding must match a fresh local scan. Dry run prints the diff; `--apply` writes atomically, re-scans, and restores the original bytes if verification fails. `--run-tests` requires `--apply` and runs repository tests without a shell. Exit `0` proposed/verified, `1` rejected and restored, `2` scan/config/selection/agent error. Batch: `--all --max-fixes 3 --apply`. Dependency findings are not edited by local fix. | `#local-fix` |
| `mcp` / With an AI agent | "Give your agent the evidence tools." | `python -m cli.onyx mcp`<br>plus client JSON config (below) | Local scan and fix tools need no token, but need backend dependencies and scanner binaries. API tools use `ONYX_API_URL` and `ONYX_API_TOKEN`; creating a gate needs `write:gate`, reading gate results accepts `read:gate` or `write:gate`. Store tokens in the MCP client's secret storage. Test execution is intentionally not exposed over MCP. | `#mcp` |
| `self-host` / Self-host | "Run the whole platform yourself." | `git clone https://github.com/Sagar4173/ONYX.git`<br>`cd ONYX`<br>`cp backend/.env.example backend/.env`<br>`docker compose up -d --build` | Docker with Compose. Edit `backend/.env` before starting (at least `SECRET_KEY`, `MONGODB_URI`, `FRONTEND_URL`); the Compose stack includes MongoDB, Redis, and Ollama services. Cloud AI keys can replace local Ollama. No paid tiers. Full details live in `docs/INSTALLATION.md`; hosted Oracle notes live in `deploy/oracle/README.md`. | `#self-host` |

MCP client config block (fixed strings, copied from `docs/CI_GATE.md` with the
token placeholder shown, never a real token):

```json
{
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
}
```

Copy behavior:

- Each command block renders the command in a `<pre><code>` with a visible
  copy button (minimum 44px hit target) labelled `Copy` with an accessible
  name that includes the block context, and an `aria-live="polite"` status
  text ("Copied"). Confirmation resets after ~2 seconds.
- On clipboard failure, keep the text selectable and announce "Copy failed —
  select the command to copy" without throwing an unhandled error.
- No automated copying, no clipboard reads, no analytics events.

### 2.6 Coverage, limits, and public aggregate (`CoverageSection`)

- Header: eyebrow `COVERAGE & LIMITS`; H2 "Fourteen integrations. No black
  boxes."; intro: "What runs, what is optional, and where the limits are."
- Scanner matrix: six category groups matching `landingPageData.js` category
  names and all 14 entries (names retained):
  - SAST: Semgrep, Bandit, CodeQL, AI App Security
  - Secrets: GitLeaks, Detect Secrets, SOPS
  - SCA: Safety, Dependency Governance
  - Container: Trivy
  - DAST: OWASP ZAP, Nuclei
  - IaC: Checkov, Lynis
  Each row shows the scanner name, one factual line from the existing `what`
  descriptions, and a runtime label derived from verified availability
  metadata (for example "Ships with backend" vs "Requires host binary/CLI").
  Availability labels must be verified against backend scanner registration
  before implementation; where a label cannot be verified, only the factual
  description is shown. Emoji `icon` fields are removed from both the scanner
  and framework data and from the UI.
- Honest limits block (four hairline rows, plain text):
  1. Missing scanner binaries are skipped and omitted from `scanners_used`.
  2. If no scanner is available, the scan records an error and exits `2` unless
     `--allow-scan-errors` is used; the PR gate fails closed by default.
  3. Local fixes are validated by re-scan (and optional tests); dependency
     findings are not edited locally.
  4. AI narratives and enrichment are optional and provider-dependent;
     deterministic risk/security scores stay in code.
- Framework mappings band: list the 10 frameworks from `complianceFrameworks`
  (OWASP Top 10, SOC 2, PCI-DSS, HIPAA, GDPR, ISO 27001, NIST CSF, NIST, SOX,
  CIS) as plain text codes in a two-row mono grid, with the statement:
  "Mapped controls support your own review and reporting. They are not a
  certification, audit opinion, or compliance guarantee." No emoji, no badge
  styling that implies certification.
- Public aggregate strip: a modest four-cell data readout labelled "PUBLIC
  INSTANCE / LIVE AGGREGATE", populated from the existing
  `GET /api/stats/public` response (`total_scans`, `total_vulnerabilities`,
  `total_users`, `uptime_percentage`). Values of zero, null, missing, or fetch
  failure render `—` (never "0%" uptime or animated counting). No polling, no
  retry loop, no loading skeleton; one fetch on mount with an abort on unmount.

### 2.7 Pricing, closing CTA, and footer

- Pricing (`PricingSection`, `#pricing`): keep the honest "$0" message and the
  three plans from `pricingPlans` (`Hosted`, `Self-hosted`, `Source`) with
  their existing destinations (`/register`, `/documentation`, GitHub). Restyle
  as a spec-sheet comparison rather than rounded SaaS cards: plan name, `$0`
  set in display serif, period label, short description, feature list, single
  CTA. Heading stays "Free to use. No paid tiers." No new plans, trials, or
  invented quotas.
- Closing CTA (`ClosingCtaSection`, `#start`): centered editorial band on
  obsidian. H2 "Make every merge provable." Primary "Create account" →
  `/register`; secondary "Run ONYX locally" → `#field-manual`; tertiary text
  link "Read the docs" → `/documentation`. A subtle static aperture ring or
  engraved seal mark may sit behind/above the copy (no animation).
- Footer (`LandingFooter`): existing lockup and legal links preserved. Columns:
  Product (`#lens`, `#product`, `#field-manual`, `#coverage`, `#pricing`);
  Resources (`/documentation`, `/documentation#local-scan`, `/documentation#mcp`,
  `/status`, GitHub repository); Legal (`/terms`, `/privacy`, `/legal`,
  `/contact`). Tagline: "Security intelligence with its evidence attached."
  Copyright line keeps the current year logic. All links meet 44px touch
  targets and have visible focus states.

## 3. The Aperture Scene and Fallbacks

### 3.1 Visual definition

The aperture is a machined optical lens assembly rendered in real time inside a
fixed square stage:

- **Barrel**: obsidian-black anodized metal with subtle wide knurling and
  machined grooves; matte roughness with a soft specular roll-off.
- **Brass ring**: a brushed brass aperture ring surrounding the front element,
  with engraved tick marks at every 15 degrees and longer calibration ticks at
  each quarter. Engraved labels are `SIGNAL`, `SCAN`, `EVIDENCE`, `GATE`, and a
  small `ONYX / 001` serial mark; text may be a generated canvas texture mapped
  onto the ring.
- **Aperture blades**: nine overlapping dark gunmetal blades forming a
  polygonal opening. Their rotation changes the opening diameter; a brass edge
  highlight catches the key light.
- **Front glass**: a physical-material dome with clearcoat and low roughness,
  using a locally generated procedural environment map (no remote HDRIs). No
  transmission/refraction render pass, to keep GPU cost bounded.
- **Signal plane**: behind the aperture, a layered dark plane shows faint code
  lines and three severity nodes (brass, crimson, jade). It is visible only
  through the opening and grows clearer as the aperture opens.
- **Lighting**: warm key from upper-left, brass rim light from the right, low
  cool fill. Background is transparent/obsidian with a soft vignette; no
  particles, lens flare, or glow bloom.
- **Camera**: fixed perspective, slight three-quarter view; idle pose tilted
  ~8 degrees, rotating no more than ±6 degrees across the scroll; pointer
  parallax moves at most ±2 degrees and is disabled for touch/reduced motion.

The hero displays the hero poster still inside its instrument frame. The single
live WebGL canvas is mounted only inside the Evidence Flow's sticky stage on
qualifying desktop viewports. Mobile, reduced-motion, short-viewport, and
fallback presentations use the committed stills and never create a WebGL
context.

### 3.2 Scroll-to-visual mapping

`apertureState.js` is a pure module (no DOM, no Three.js) importable by tests:

- Input: normalized progress `p` in `[0, 1]` across the Evidence Flow section,
  and an optional `reduced`/`stacked` flag.
- Output: `{ stageIndex, stage, openness, focus, sweep, ringTurns, seal,
  codeVisibility, nodeIntensity }` with:
  - `stageIndex`: 0 for `p < 0.25`, 1 for `0.25–0.5`, 2 for `0.5–0.75`,
    3 for `p >= 0.75`.
  - `openness`: closed (`0.08`) in Signal easing to `0.65` in Scan, `0.9` in
    Evidence, then stopping down to `0.45` in Gate.
  - `focus`: 0 → 1 ease across Scan → Evidence.
  - `sweep`: one-pass ring sweep during Scan, idle thereafter.
  - `ringTurns`: quarter-turn alignment per stage, settling in Gate.
  - `seal`: 0 until the Gate stage begins, then eases to 1 with the seal mark.
- Pure easing helpers are deterministic and tested at boundaries, midpoints,
  and clamped out-of-range inputs.
- Stage changes update React state only when `stageIndex` changes; per-frame
  values are passed imperatively to the scene controller so scrolling does
  not trigger React re-render loops.

### 3.3 Technical approach

- **Dependency**: add `three` as the only new runtime dependency, imported
  dynamically inside the lazy `ApertureCanvas` chunk. No
  `@react-three/fiber`, `@react-three/drei`, postprocessing, physics, or
  animation libraries. Pin the resolved version in the lockfile using the
  repository's package manager, and verify the renderer API against current
  Three.js documentation before coding.
- **Renderer**: WebGL 2 via `WebGLRenderer`, created with `antialias: true` and
  `alpha: true`; `renderer.setPixelRatio(Math.min(window.devicePixelRatio,
  1.5))`; ACES filmic tone mapping. No second renderer path is added.
- **Scene**: procedural geometry only (lathe/cylinder/torus/ring groups for
  barrel and brass ring, curved plane/blade geometry for nine blades, sphere
  segment for glass, plane for signal layer). All materials and the procedural
  environment are generated in code; no network assets.
- **Lifecycle / loading gate**: the `ApertureCanvas` module is mounted in the
  Evidence Flow's sticky stage and requested via dynamic `import()` only when
  all of the following hold:
  1. viewport width ≥ 1024px and height ≥ 600px at mount and on resize
     (crossing below tears down the scene and shows stills);
  2. `prefers-reduced-motion: no-preference`;
  3. WebGL 2 is available in a probe canvas;
  4. the stage is within one viewport of entering (IntersectionObserver) and
     the browser is idle after first paint (existing `requestIdleCallback` with
     a `setTimeout` fallback).
  The chunk is not fetched on mobile, reduced-motion desktops, or if WebGL
  fails the probe.
- **Render loop**: no perpetual full-speed loop. The scene renders on demand
  when state/pointer changes ease toward a target, then stops; it pauses when
  the stage is offscreen, when `document.visibilityState` is hidden, or on
  `webglcontextlost`. Geometry, materials, textures, render targets, and the
  renderer are disposed on unmount.
- **Failure handling**: dynamic import failure, `WebGLRenderer` construction
  failure, shader compile failure, or context loss logs a single non-secret
  console warning and switches permanently to the still presentation. No
  blank canvas, no error toast, no retry storm.
- **Still frame assets**: provide committed local images under
  `frontend/src/assets/marketing/aperture/` — one still per act (Signal, Scan,
  Evidence, Gate) plus a hero poster (Evidence pose). They are rendered from
  the same scene with a small development script under `frontend/scripts/`
  (using the existing dev Playwright dependency or an offscreen render) and
  optimized to WebP/AVIF with explicit width/height and `loading`/`decoding`
  attributes. Total image budget: hero poster ≤ 120KB and four stage stills
  ≤ 110KB each (gzip-equivalent transfer). The posters are art-directed assets,
  not screenshots of a placeholder.

### 3.4 Accessibility of the scene

- The canvas is `aria-hidden="true"` and non-focusable; it conveys no
  information that is not in the act copy and product plates.
- In sticky desktop mode, act copy and stage controls are fully keyboard
  usable; the scene is never required to read or operate the page.
- When `prefers-reduced-motion: reduce`, only static stills are shown; no canvas
  is imported, no transition depends on scroll position, and all four acts are
  visible in the stacked layout.
- In stacked/mobile mode each act shows its matching still image with `alt`
  describing the aperture state, and stage buttons are omitted.

## 4. Documentation Quick Start

- `DocumentationPage` keeps its existing `ONYX Documentation` heading, route
  behavior, and all existing reference content below the new Quick Start.
- Add a paper-styled Quick Start band immediately below the page header:
  - eyebrow `QUICK START / CHOOSE YOUR PATH`;
  - heading "Start from the path you are on.";
  - the same six intents from `fieldManualData.js` rendered as compact manual
    entries (title, one-line description, primary command with copy button, and
    an in-page link to the detailed reference anchor). They use the paper
    tokens on a `--onyx-paper` band, with no emoji.
- Add stable anchors on existing/new docs blocks so every `docsHref` in
  `fieldManualData.js` resolves:
  - `#quick-start` on the Quick Start band;
  - `#local-scan` and `#pre-push-hook` around the local scan and hook content
    (existing "Automation and Local Use" material extended with the documented
    local scan/hook commands);
  - `#local-fix` around local fix commands;
  - `#mcp` around the MCP configuration block;
  - `#pr-gate` around the PR gate usage content (GitHub App, Actions step,
    CLI);
  - `#ci-gate-api` around the gate API endpoints (`POST /api/ci/gate`,
    `GET /api/ci/gate/{gate_id}`, SARIF download);
  - `#self-host` around a concise self-host block linking to
    `https://github.com/Sagar4173/ONYX/blob/master/docs/INSTALLATION.md` and
    `deploy/oracle/README.md`.
  Where an existing docs block already covers the content, add an anchor and
  preserve the text; do not duplicate large sections. New short blocks only
  summarize verified commands already present in living docs.
- Hash navigation: `DocumentationPage` scrolls to `location.hash` on mount and
  on hash change using `document.getElementById`, with a small delay only if
  needed for layout, and without stealing keyboard focus unexpectedly. The
  landing navbar/field manual links to `/documentation#<anchor>` work from both
  cold loads and in-app navigation.
- Existing copy-to-clipboard code examples remain; new Quick Start copy
  buttons reuse the shared `CopyButton` primitive.

## 5. Component Architecture and Data

Proposed file layout under `frontend/src/components/marketing/` (exact naming
can adjust in the plan, but boundaries stay):

- `LandingPage.jsx` — page orchestration, section order, legacy hash rewrite,
  hash-on-load scroll. No data fetching except through `CoverageSection`.
- `landingPageData.js` stays the single source for the existing scanner,
  framework, and pricing lists (trimmed to those lists; emoji `icon` fields
  removed; unused exports for the superseded sections dropped), and its test
  file is updated in place.
- `landingContent.js` holds new static landing content: hero copy/facts,
  aperture acts, product plates, limits, and the legacy hash map. It imports
  the scanner/framework/pricing lists from `landingPageData.js` where needed.
- `fieldManualData.js` — the six intents: id, label, title, description,
  prerequisites, command blocks `{ id, label, code, note }`, outcome, docsHref
  list. Imported by `FieldManualSection` and `DocumentationPage`.
- `sections/`:
  - `LandingNavbar.jsx` (replaces existing)
  - `LandingHero.jsx` (replaces `HeroSection.jsx`)
  - `EvidenceFlowSection.jsx`
  - `ProductProofSection.jsx`
  - `FieldManualSection.jsx`
  - `CoverageSection.jsx`
  - `PricingSection.jsx` (restyled in place, same actions)
  - `ClosingCtaSection.jsx`
  - `LandingFooter.jsx` (refined in place)
- `aperture/`:
  - `ApertureCanvas.jsx` — dynamic import boundary, capability gate,
    IntersectionObserver/visibility handling, still fallback.
  - `apertureScene.js` — Three.js scene factory with `mount(container)` and
    `setState(state)`, `resize()`, `dispose()`.
  - `apertureState.js` — pure progress → visual state mapping.
  - `ApertureStill.jsx` — responsive still image component.
- `primitives/` (inside marketing, not the global design system):
  - `CopyButton.jsx`
  - `SectionIntro.jsx` (eyebrow, title, intro, optional meta)
  - `InstrumentFrame.jsx` (hairline frame ticks + plate label)
  - `ProductPlate.jsx` (frame + caption + illustrative-view note styling)
  - `CodeBlock.jsx` (dark command inset with mono code + CopyButton)
- `DocumentationPage.jsx` — add `QuickStartSection` (can live in
  `marketing/docs/` or in the same file if small); otherwise preserve content.
- Files superseded by the new page are deleted once unused: `HeroSection.jsx`,
  `FeaturesSection.jsx`, `ScannersSection.jsx`, `IntegrationsSection.jsx`,
  `WhyOnyxSection.jsx`, `ComplianceSection.jsx`, `CTASection.jsx`,
  `TypeWriter.jsx`, and `FixSuggestionModal.jsx` if no remaining importers.
  Before deletion, verify with a repository-wide search; shared components
  such as `OnyxLockup`, `StyleComponents`, and the global design system stay
  untouched. `landingPageData.test.js` is updated for the trimmed data module.
- No changes under `backend/`, `deploy/`, or `docs/` (other than this spec and
  the later plan). No new global state, router changes, or API client methods.

State and data flow:

- `LandingPage` holds no scroll state. `LandingNavbar` owns its scrolled boolean
  and mobile menu state. `EvidenceFlowSection` owns scroll progress, active
  stage, and stacked-mode detection; it passes the state to `ApertureCanvas`
  and renders act copy/plates. `FieldManualSection` owns active intent and
  delegates copy feedback to `CopyButton`. `CoverageSection` owns its single
  abortable stats fetch. `DocumentationPage` owns hash scrolling only.
- All content comes from local modules; no runtime content fetching beyond the
  existing public stats endpoint. All external links use the canonical GitHub
  URL only.

## 6. Accessibility and Performance

Accessibility targets (WCAG 2.2 AA):

- One `<h1>` per page; headings descend in order (`h2` sections, `h3` acts,
  plates, and intents). Landmarks: header/nav, `<main>` (add on LandingPage
  and DocumentationPage wrappers), footer, sections with accessible names.
- Add a visually-hidden-until-focused "Skip to content" link pointing to
  `#main-content`.
- All interactive elements are native `<button>`/`<a>` where possible, with
  visible `:focus-visible` rings, 44px minimum touch targets, and no
  keyboard traps.
- Tabs follow the ARIA APG tabs pattern; stage controls follow a button-list
  pattern with `aria-current="step"`; copy confirmations use an
  `aria-live="polite"` region.
- Color is never the only signal (severity includes text labels; statuses
  include words). Decorative marks and canvas are `aria-hidden`.
- Reduced-motion behavior in Section 3; no flashing content; no auto-playing
  motion.
- Responsive checks at 320px, 390px, 768px, 1024px, 1280px, 1440px widths and
  200% browser zoom: no horizontal scrolling, no clipped commands (code blocks
  scroll horizontally within their own container), no overlapping sticky
  content.

Performance budgets and methods:

- Record baseline `npm run build` chunk sizes before implementation. Budget:
  initial landing-route JavaScript and CSS increase ≤ 20KB gzip versus the
  baseline; the lazy aperture chunk (including Three.js) ≤ 220KB gzip and is
  never requested on mobile or reduced-motion.
- Hero poster and four stills total ≤ 560KB on disk / transfer as budgeted in
  Section 3.3; explicit dimensions and `aspect-ratio` prevent CLS.
- Lab targets on the production build: LCP ≤ 2.0s on desktop and ≤ 2.5s on
  emulated mobile (Fast 3G/slow CPU as available in tooling), CLS ≤ 0.05,
  INP-style interaction latency ≤ 200ms. Measure with Playwright/Performance
  APIs or Lighthouse if available locally; report actual measured values and
  the tool used, or state clearly what could not be measured.
- One WebGL context, DPR capped at 1.5, on-demand rendering, paused offscreen,
  disposed on unmount and below-threshold resize.
- Existing fonts are bundled via `@fontsource`; no new font downloads. No
  remote assets or third-party origins.

## 7. Security, Privacy, and Honesty

- No backend or authentication changes; no new endpoints. The only runtime data
  request on the public site is the existing unauthenticated
  `GET /api/stats/public` aggregate, fetched with no credentials, abortable,
  and rendered with `—` on failure.
- No secrets, tokens, emails, or user data in static content. MCP/code examples
  use placeholders only. Nothing is logged except a single non-secret scene
  fallback warning.
- Copy buttons write only fixed strings from `fieldManualData.js` to the
  clipboard.
- External links are limited to the canonical ONYX GitHub repository and docs
  paths with `rel="noopener noreferrer"`; no user-controlled URLs are rendered.
- No `eval`, inline scripts, remote frames, or third-party scripts; assets are
  local and bundle-friendly for the existing nginx/CSP deployment.
- Honesty review is part of verification: every numeric and capability claim
  maps to a code/doc source; framework mapping is described as not a
  certification; limits are visible; no invented logos, customers, or metrics.

## 8. Verification

Automated frontend tests (Vitest + Testing Library, following existing test
patterns and colocated test files):

- Content integrity: scanner count is 14 with the six category labels; pricing
  plans/actions unchanged; framework list has 10 entries and the "not a
  certification" text renders; no emoji icon is rendered for scanners; no
  fabricated "trusted by" or certification claims appear.
- Palette test: contrast checks for the new paper/dark pairs meet 4.5:1 for
  body/label text and 3:1 for large/UI marks.
- `apertureState`: stage boundaries at 0.25/0.5/0.75, clamping below 0 and
  above 1, monotonic openness per act, seal only in Gate, deterministic output.
- `EvidenceFlowSection`: all four acts' text present in DOM; in sticky mode
  the active stage marks `aria-current="step"` and activating a stage button
  selects that act; in stacked mode four stills with alt text render, no
  stage buttons or canvas are rendered, and the mode gates honor mocked
  matchMedia/window size.
- `ApertureCanvas`: does not request the scene on reduced motion, small
  viewports, or failed WebGL probe; when the dynamic import rejects or the
  scene factory throws, renders `ApertureStill` and does not retry; unmount
  calls dispose; IntersectionObserver/visibility changes pause rather than
  render.
- `FieldManualSection`: six intents present with exact ids; roving tabindex and
  arrow/Home/End/Escape behavior; clicking each intent shows its commands and
  docs link; commands match approved strings; copy button calls
  `navigator.clipboard.writeText` with the exact command, shows "Copied", and
  handles rejection with the failure message.
- `DocumentationPage`: still renders `ONYX Documentation`; Quick Start renders
  the six shared intents; every `docsHref` hash from `fieldManualData.js`
  resolves to an element id in the rendered documentation page; existing API
  reference text still renders.
- `LandingPage`: section anchors exist (`#lens`, `#product`, `#field-manual`,
  `#coverage`, `#pricing`, `#start`); legacy hash rewrite maps old hashes to
  new anchors; CTA links navigate to `/register`, `/login`, `/documentation`;
  mobile nav opens, closes on Escape and link selection, and restores focus;
  stats fetch failure/zero renders `—`; unmount aborts the fetch.
- Regression: all existing tests (603 at the time of writing) continue to pass
  after updating superseded tests; no tests deleted except for removed legacy
  sections/data, with replacement coverage above.

Repository checks (from `frontend/`):

- Targeted Vitest runs during development, then `npm test -- --reporter=dot`.
- `npm run lint` (0 errors; warnings do not increase), `npm run format:check`,
  `npm run build`.
- `npm audit --omit=dev` reports 0 vulnerabilities after adding `three`.
- Confirm `git diff` touches only intended frontend files, new assets, scripts,
  spec/plan docs, and the lockfile.

Browser verification (Playwright, production build served locally and later
live):

- Viewports: 1440×900, 1280×720, 1024×768, 768×1024, 390×844, 320×568; plus
  200% zoom spot-check.
- Qualifying desktop: WebGL canvas is created and draws (non-blank pixels
  sampled); hero/flow copy and stage controls work; scrolling through the
  Evidence Flow updates the stage only at act boundaries; no canvas chunk is
  requested when emulating mobile, reduced motion, or after forcing WebGL
  probe failure.
- Fallbacks: `prefers-reduced-motion: reduce`, mobile viewport, blocked WebGL
  (probe returns null), forced dynamic-import failure (route block via
  Playwright) — all render stills and keep every act readable.
- Field Manual and docs Quick Start: keyboard-only traversal, tab switching,
  copy success (clipboard permission granted) and failure (permission denied),
  docs deep links scroll to anchors on cold navigation and in-app navigation.
- No horizontal overflow at 320px/200% zoom; command blocks scroll internally;
  mobile menu focus behavior verified.
- Capture and inspect full-page screenshots for desktop and mobile, hero and
  each major band, before committing the final switchover. Fix visual defects
  found (spacing, clipping, contrast, unbalanced composition).
- Performance: capture build chunk sizes before/after, network requests, and
  lab LCP/CLS measurements where tooling permits; report measured numbers and
  methodology honestly. If the aperture chunk or main-thread cost exceeds
  budgets, reduce scene complexity first; if still over, ship the still-scroll
  presentation as the release experience rather than exceeding budgets.

Live deployment verification (after CI and Oracle auto-deploy):

- Wait for GitHub Actions and Oracle auto-deploy; confirm
  `https://onyx.ajuna.website/health` reports the new HEAD commit and
  `healthy`.
- Load the live landing page in Playwright over HTTPS: no console errors, all
  assets 200, WebGL canvas renders where supported, Field Manual tabs/copy
  work, `/documentation#local-scan` and `/docs` load and scroll, nav links and
  auth CTAs behave as before, and mobile layout renders.
- Report anything not verified live (real low-end device performance, physical
  mobile GPU behavior) as unverified rather than assumed.

## 9. Rollout, Compatibility, and Risks

- Implementation proceeds task-by-task on `master` per the approved execution
  style, with Build owning all edits and specialist agents advisory only. New
  sections can be built alongside existing ones; the switchover commit replaces
  `LandingPage` and removes superseded sections only after the new page passes
  tests and browser review, so every pushed commit stays buildable.
- Compatibility: routes, auth redirects, `#pricing` anchor, `ONYX
  Documentation` heading, existing docs reference content, and all existing API
  references remain. Legacy landing hashes are rewritten before scrolling.
  No backend, deploy, environment, or data migrations.
- Rollback: revert the frontend commits (including the lockfile change) and
  redeploy through the normal push flow; no persistence or data changes to undo.
- Risks and mitigations:
  - **WebGL performance / quality**: mitigated by capability gates, on-demand
    rendering, DPR cap, a single context, lazy chunk, still fallback, and
    measured budgets; stills must be release-quality.
  - **Sticky narrative usability**: limited to large-enough desktop viewports;
    stacked fallback for small heights, zoom, mobile, and reduced motion.
  - **Command drift**: Field Manual and docs Quick Start share one data module;
    strings are verified against living docs and tests assert exact commands
    and anchor resolution.
  - **Dependency footprint**: only `three` is added, dynamically imported and
    excluded from the initial bundle; if the budget fails, the fallback still
    presentation can ship without it while keeping the dependency out of the
    initial route.
  - **Honesty regression**: copy assertions and manual source mapping during
    implementation keep claims aligned with code/docs; compliance language
    stays non-certifying.
  - **Light paper band contrast**: dedicated tokens plus automated contrast
    tests.
  - **Clipboard limitations**: failure message keeps commands selectable; HTTPS
    and localhost support the Clipboard API.
- Phase 2 (not part of this spec): apply the same typography, instrument
  motifs, command patterns, and component principles to the authenticated app
  surfaces once this public experience is live and reviewed.
