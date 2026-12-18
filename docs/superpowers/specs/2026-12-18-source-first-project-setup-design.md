# ONYX Source-First Project Setup and GitHub Connection — Design Spec

**Date:** 2026-12-18

**Status:** Draft — awaiting review

## Problem

Creating a project in ONYX is currently a vertical modal form (`ProjectForm`)
that opens from the Projects page:

- the modal is narrow and cramped, with awkward spacing and overlapping
  visual weight;
- Category defaults to `Other` from a fixed list and ignores repository
  context;
- Repository URL, branch lookup, and a permanently visible password-style
  access-token field are presented as one block even though most repositories
  need no token;
- branches are fetched separately from URL validation and visibility is never
  checked, so the form cannot tell a public repository from a private one or
  from one that requires credentials;
- the form cannot use a GitHub connection, so every private GitHub repository
  requires manually pasting a token;
- project editing is implemented three different ways (`ProjectForm`,
  `EditProjectModal`, and `SettingsTab`) with different fields and behavior;
- project tokens are stored in plaintext on the project document even though a
  Fernet field-encryption service already exists.

The result is a slow, error-prone setup experience and inconsistent project
data across create, edit, and project details.

## Goals

- Replace New Project modal with a dedicated, comfortable, source-first setup
  page at `/projects/new`.
- Make repository access the first step and reveal credentials only when
  actually needed.
- Tell the truth about public, private, unavailable, and unauthenticated
  repositories instead of guessing.
- Fetch all selectable branches for the confirmed repository in the same
  inspection flow.
- Auto-suggest the project category from repository metadata, while allowing
  the user to choose any built-in category or enter a custom category.
- Add an optional GitHub OAuth App connection so connected users can pick from
  repositories they can access, including private repositories.
- Share one canonical project form between create and edit, and remove the
  duplicated edit implementations.
- Store project tokens encrypted at rest, never return secret material to the
  browser, and keep ONYX's use of OAuth access read-only by construction.
- Keep the existing Obsidian & Brass design system and add no new frontend
  dependencies.

## Non-Goals

- No GitLab, Bitbucket, Gitea, or other source-provider OAuth connections in
  this iteration.
- No organization-wide or team-shared GitHub connection. A connection belongs
  to one ONYX user.
- No GitHub write operations through the OAuth connection. ONYX does not push,
  open pull requests, create checks, or modify repositories with it.
- No changes to the existing GitHub App PR gate, webhook gate flow, or GitHub
  App configuration.
- No AI/LLM-based category inference. Suggestions are deterministic and
  explainable.
- No automatic first scan after project creation.
- No controls for project fields that are not wired into scanning behavior
  (`scan_paths`, `exclude_paths`, `scan_schedule` are not exposed in the new
  form).
- No paid plans, billing, or unrelated redesigns.

## 1. Product Experience

### 1.1 Routes and entry points

- Add `/projects/new` as an authenticated page inside `MainLayout`.
- The Projects page "New Project" action navigates to `/projects/new` instead
  of opening a modal.
- Successful creation navigates to `/project/:projectId` and invalidates the
  project, analytics, and template queries.
- On mobile the page is a single column. On desktop it uses a main column and
  a sticky right-hand Setup Summary; the summary moves below the form content
  on narrow screens.
- The page uses the existing dark surfaces, brass accents, `font-display`
  headings, `font-mono` eyebrow labels, rounded-onyx controls, focus rings,
  and spacing scale. No new font, color, or component library is introduced.

### 1.2 Layout and sections

The page presents three numbered sections in task order:

1. **Source** — repository connection or URL, access state, branch, and
   repository metadata.
2. **Project details** — name, description, category (suggested or custom),
   priority, and tags. Status is edit-only. Advanced metadata stays secondary.
3. **Scanning** — scanner cards, Auto-scan on push, and scan timeout in an
   expandable Advanced area.

The sticky **Setup Summary** shows:

- repository name and access label (Not selected / Checking / Public / Private /
  Token required / Unreachable);
- selected branch;
- selected or suggested category;
- enabled scanner count;
- the primary Create project / Save changes action;
- a concise inline list of missing requirements when disabled.

All labels are associated with controls. Validation errors use
`aria-invalid`/`aria-describedby` and an error summary; status changes are
announced without stealing focus. The form does not use staggered animation
that hides controls or causes layout overlap.

### 1.3 Source step

The Source section offers two ways to choose a repository, with manual URL
always available:

- **Connected GitHub repository picker** — shown only when GitHub OAuth is
  configured on the server.
- **Enter a repository URL** — always available.

If GitHub OAuth is not configured, the page states plainly that GitHub
connection is not configured on this server and shows no Connect button. It
does not show a disabled or fake connect control.

#### GitHub connection states

The Source section and Settings integration card share the same connection
status model:

| State | UI behavior |
|---|---|
| Not configured | No Connect action. Explanatory line only. Manual URL entry continues normally. |
| Configured, disconnected | **Connect GitHub** action with scope disclosure. |
| Configured, connected | Connected account avatar/login, repository picker, and a Change/Reconnect affordance. |
| Needs reauthorization | Account still named, but marked "Reconnect GitHub required"; repository picker disabled until reconnected or user enters a URL/token. |

Scope disclosure is explicit before leaving ONYX:

> ONYX requests `repo`, `read:user`, and `offline_access`. GitHub's `repo` scope
> is broad. ONYX only uses this connection to inspect and read repositories,
> never to push or change them. Use a fine-grained access token instead if you
> want narrower repository access.

Selecting **Connect GitHub** calls the authenticated connect endpoint, then
redirects the browser to GitHub. Returning from GitHub shows a success or
safe error state and removes OAuth query markers from the browser URL.

The repository picker:

- loads pages of accessible repositories on demand (50 per page) with load
  more;
- filters the loaded repositories with a search box and clearly says when more
  pages have not been loaded;
- shows repository `full_name`, description, language, `Public`/`Private`
  badge, and archived state;
- fills the manual repository field with the selected repository URL and
  immediately runs the same repository inspection used for manual URLs;
- never receives or stores a GitHub token in the browser.

A connected account is used automatically for `github.com` repository URLs when
no explicit token has been entered. For other hosts, only the user-entered
repository URL and token are used; an OAuth token is never sent to another
host.

#### Manual URL inspection and visibility

Entering a repository URL triggers a debounced (`400 ms`) request to the
repository inspection endpoint. Changing the URL clears the previous result,
branch choice, suggested metadata, and any transient token typed for the old
URL.

The UI has explicit states:

| State | Meaning | What the UI shows |
|---|---|---|
| Checking | Request is in flight. | Progress label; Create disabled until resolved. |
| Ready — public | Repository was confirmed accessible without credentials (GitHub `private: false`) or is anonymously readable on another supported git host. | `Public` or `Publicly accessible` badge, metadata, branches. No token field. |
| Ready — private | Repository was confirmed accessible with a credential or GitHub connection. | `Private` badge, branch selector, and which access method succeeded. OAuth token itself is never shown. |
| Credential required | The repository could not be confirmed anonymously, or supplied credentials were not accepted. | Honest "private or unavailable" copy and a password-type token field with **Check access**. |
| Unreachable | Invalid/blocked URL, timeout, network failure, provider outage, or rate limit. | Safe, specific message and **Retry**. |

Important honesty rules:

- For GitHub without credentials, a 404 cannot distinguish a private repository
  from a missing repository. The message is **"This repository is private or
  unavailable. Enter an access token to check access."**, never "Private".
- With an accepted credential, GitHub metadata may confirm `private: true` and
  show `Private`.
- Invalid credentials show actionable copy without echoing the token: "That
  credential could not access this repository. Check the token's repository
  access and try again."
- An expired/revoked GitHub connection is reported as a reconnect-needed state,
  with both **Reconnect GitHub** (when configured) and the token field.
- Raw git errors, HTTP bodies, host diagnostics, and credentials never appear
  in the UI.

Token field behavior:

- Visible only in the credential-required state, with a clear label and helper
  text. For GitHub, helper copy names acceptable token types (fine-grained
  token with read access to repository contents/metadata, or a classic token
  with `repo` access).
- `type="password"`, `autocomplete="off"`, never stored in localStorage,
  sessionStorage, URL, or React Query cache.
- Submitting the token runs the same inspection with that one request. On
  create it may be submitted with project creation; on edit a successfully
  checked token becomes the pending project token only when the project is
  saved.
- A token is cleared from component state when the URL changes or the form is
  closed.
- Edit mode never returns or pre-fills a saved token. It shows "Token saved"
  with **Keep saved token**, **Replace token**, and **Remove** actions.

#### Branch selector

When inspection returns `ready`, branches are already present in the same
response. The branch selector is a searchable combobox:

- default branch is preselected and marked `default`;
- branch list is sorted with default first;
- typing filters branches without another network request;
- keyboard navigation, Enter to select, Escape to close, and listbox ARIA
  attributes are supported;
- an existing user selection is preserved across a re-inspection if that branch
  still exists, otherwise the default branch is selected;
- an empty repository (no branches) is shown honestly and blocks project
  creation with "This repository has no branches yet. Push a commit before
  creating a project.";
- the backend cap is raised from 500 to 2,000 branches. If a repository exceeds
  the cap, the response sets `branches_truncated: true`; the selector shows the
  truncation and allows manual branch entry only in that case.

### 1.4 Project details and category

- Repository metadata pre-fills project name (humanized repository name) and
  description only while those fields are pristine. Once the user edits a field,
  later repository changes never overwrite it. Clearing the repository clears
  auto-filled values only if they are still pristine.
- Category is chosen from existing built-in categories plus **Custom
  category…**. Previously used custom category names for the user's projects
  may be offered as suggestions, deduplicated case-insensitively.
- On a new project the category starts unset until inspection. When a
  suggestion is returned and the user has not touched Category, it is applied
  automatically with a short explanation (for example, "Suggested from
  language HCL and topic terraform"). A **Change** action remains visible.
- If no suggestion is returned, Category stays unset and the user chooses one;
  the form does not silently select `Other`.
- Once the user selects a category, types a custom category, or edits Category
  in any way, later suggestions never overwrite it. Changing the repository
  updates the suggestion only while Category remains untouched.
- In edit mode the saved category is always preserved. If the current
  suggestion differs, it is shown as an optional **Use suggestion** hint and
  never applied automatically.
- `Custom category…` reveals a required text input: trimmed, 1–50 characters,
  no control characters, whitespace collapsed. Built-in categories and custom
  categories are mutually exclusive.

### 1.5 Scanning section

- All implemented repository scan types (`sast`, `secrets`, `dependency`) are
  enabled by default for every project, regardless of category. Selecting a
  category never toggles scanners or silently reduces coverage.
- The `/api/projects/templates` category `default_scanners` values are aligned
  to all supported repository scan types so API data matches this behavior.
- Users may explicitly toggle scanner cards off/on. The summary shows the
  enabled count.
- Advanced area contains the functional fields only:
  - **Auto-scan on push** with accurate helper copy: starts a scan when ONYX
    receives a repository push webhook.
  - **Scan timeout** in minutes, range 5–180, default 60.
- Tags remain editable as chips.
- Priority remains available in Project details. Status appears only in edit
  mode.
- `scan_paths`, `exclude_paths`, and `scan_schedule` are not displayed because
  current repository scanners do not honor them. Existing stored values are
  preserved untouched.

### 1.6 One canonical form for create and edit

Replace the create modal and both older edit implementations with one shared
form component used by:

- `/projects/new` (create mode);
- the project Settings tab (edit mode).

Cleanup:

- Remove `ProjectForm` modal usage from `ProjectManagement`; its New Project
  button routes to `/projects/new`.
- Remove `EditProjectModal`. Project header/general edit actions route to the
  project's Settings tab, which renders the shared form.
- Replace the duplicate basic fields inside `SettingsTab` with the shared form.
- Remove `RepositoryBranchField` use from project setup/edit once replaced by
  the inspection-backed source field. Keep `/api/projects/repository/branches`
  working for compatibility, backed by the same credential resolver.
- Shared display helper used everywhere a category appears (cards, details,
  sidebar, settings, summary): `custom_category` wins, otherwise the built-in
  label.
- Edit mode loads saved values and never re-runs a destructive reset when the
  query refreshes. Saving metadata-only edits with an unchanged repository URL
  does not require a successful re-inspection. Changing URL or branch requires
  a resolved inspection or explicit valid credential action. Changing URL
  clears the saved token and connection binding unless a replacement credential
  succeeds in the same save.

### 1.7 Settings integration card

Under **Settings → API & Integration**, alongside existing integrations, add a
GitHub connection card using the shared status model:

- unconfigured: explanatory text only, no action;
- disconnected: scope disclosure and **Connect GitHub**;
- connected: avatar/login, connected date, granted scopes, read-only usage
  note, link to manage access on GitHub, and **Disconnect GitHub**;
- needs reauthorization: **Reconnect GitHub** and disconnect option.

Disconnect opens a confirmation dialog that lists projects depending on this
connection. Confirmation calls the disconnect endpoint. The UI reports whether
remote revocation succeeded; if GitHub could not be reached, ONYX still removes
its local tokens and tells the user to revoke ONYX in GitHub settings if they
want immediate remote revocation. Dependent projects remain configured and show
that GitHub must be reconnected or a project token supplied.

## 2. Data Model and Credential Handling

### 2.1 Project model extensions

`Project` gains:

- `custom_category: Optional[str] = None` — trimmed, max 50 characters, no
  control characters; only meaningful when `category == other`, and cleared for
  built-in categories.

`RepositoryConfig` keeps its existing fields and adds:

- `credential_source: "none" | "token" | "github_connection"` default `none`;
- existing `access_token` remains the storage field for a project token, but
  new writes store ciphertext with the versioned prefix `enc:v1:`.

Invariant:

- `credential_source == "token"` requires stored token material;
- `credential_source == "github_connection"` requires no project token and is
  valid only for canonical `github.com` repository URLs;
- old documents with plaintext `access_token` are interpreted as token-backed
  even before migration completes.

Project API requests gain write-only repository controls:

- `access_token`: new plaintext token to encrypt;
- `use_github_connection: true`: bind the project owner's active GitHub
  connection;
- `clear_credential: true`: remove saved credential state.

Project API responses never contain `access_token`, ciphertext, or OAuth token
material. `RepositoryConfigResponse` exposes `credential_source` and
`has_saved_token: bool` instead. All project summary/detail serializers include
`custom_category` and `credential_source`.

Update rules:

- Changing `repository.url` clears stored token/connection binding unless the
  request supplies a new valid token or valid connection binding in the same
  update.
- Only the project owner may bind a GitHub connection; non-owner editors with
  project settings permission can use, replace, or remove an explicit project
  token.
- `use_github_connection=true` is rejected unless the project owner has an
  active GitHub connection, GitHub OAuth is configured, and the URL is
  canonical `github.com`.
- A built-in category clears `custom_category`. Custom category selection sends
  `category: "other"` plus `custom_category`. API backward compatibility keeps
  projects created by older clients without `custom_category` valid.

### 2.2 Secret storage and legacy compatibility

A single repository-credential service owns all encryption and resolution.
It uses the existing `EncryptionService` (Fernet derived from `SECRET_KEY`):

- `encrypt_secret(value)` stores `enc:v1:<fernet token>`;
- `decrypt_secret(value)` decrypts `enc:v1:` values and accepts unprefixed
  legacy plaintext for compatibility;
- no secret is ever logged, included in exception text, or serialized in an
  API response;
- an undecryptable value (for example after `SECRET_KEY` change) is treated as
  invalid stored credential with a clear "update the project token" message,
  never silently sent as a raw ciphertext token.

All code that needs a token reads through this service: repository
inspection/branches, scan cloning, gate cloning, and auto-fix. No consumer
reads `repository.access_token` directly after this change. Connection-backed
credentials are exposed only for inspection, branch discovery, and repository
scan cloning; gate cloning and auto-fix resolve project tokens only in this
iteration.

Rollout includes an idempotent maintenance script that encrypts existing
plaintext project tokens and sets `credential_source="token"` for those
projects. It supports dry-run/count reporting, never prints token values, and
can be re-run safely. Until it runs, the resolver keeps legacy projects working.

### 2.3 GitHub OAuth connection and state models

New Beanie documents (registered in `database.py` and covered by the
registration regression test):

`GitHubConnection` (one per ONYX user):

- `user_id` — unique index, references ONYX user;
- `github_user_id`, `login`, `avatar_url`;
- `status: "active" | "needs_reauthorization"`;
- `encrypted_access_token`, `encrypted_refresh_token` (optional);
- `access_token_expires_at`, `refresh_token_expires_at` (optional);
- `scopes: List[str]`;
- `connected_at`, `updated_at`, `last_refreshed_at`;
- `refresh_version: int` and short-lived refresh lease fields to prevent
  concurrent refresh-token reuse.

`GitHubOAuthState`:

- `state_hash` — unique index (raw state is never stored);
- `user_id`, validated `return_to`;
- `encrypted_code_verifier`;
- `created_at`, `expires_at` (10-minute TTL; Mongo TTL index plus explicit
  expiry check);
- single-use by atomic delete-and-return during callback.

### 2.4 Credential resolution rules

The credential service resolves credentials per operation:

- **Read operations** (`inspect`, branch discovery, repository scan clone):
  1. explicit request token, if supplied;
  2. saved project token, decrypting `enc:v1:` or legacy plaintext;
  3. project-bound GitHub connection, only if the project owner's connection
     is active and the repository host is `github.com`.
- **Write operations** (auto-fix push/PR and any future write):
  - project token only; `github_connection` is rejected with "Connect GitHub is
    read-only. Add a project access token to enable this operation."

Project-bound connection resolution always uses the **project owner's**
connection, never the acting editor's connection. Editors with settings
permission who edit a connection-backed project cannot re-bind it to their own
account; changing the URL clears the binding and requires the owner to
reconnect or a token to be saved.

For repository scans, the scan launcher resolves the project credential
server-side before cloning and passes it only to the clone operation. The token
must not be stored on `ScanReport`, scan metadata, or task payloads. The real
repository scanner's clone and default-branch retry must use the existing
credential-isolated clone environment (token injected via git environment
config, HTTPS only, no interactive prompt, no redirects) instead of embedding
credentials in URLs or calling `Repo.clone_from` without credentials. Webhook
scans resolve the owning project's credential; failure to resolve produces a
clear "GitHub reconnection or project token required" scan error.

## 3. Backend APIs and Services

### 3.1 Repository inspection endpoint

`POST /api/projects/repository/inspect` — authenticated, rate limit 20/minute.

Request:

```json
{
  "repository_url": "https://github.com/org/repo",
  "access_token": null,
  "project_id": null
}
```

- `repository_url` is required, trimmed, max 2048; embedded credentials are
  rejected with 422 before any network or git operation.
- `access_token` is optional, max 1024, write-only. When supplied and rejected,
  the response is `access_denied`; the backend does not silently retry with a
  connected account.
- `project_id` is optional for edit mode; the caller must have project settings
  permission and the saved provider credential is reused only when the URL is
  unchanged from the stored project URL.

Validation uses the existing SSRF-safe URL validator and git branch discovery
path. Unsupported schemes, blocked/private-safe destinations, and invalid URLs
return 400 with a safe message and never trigger outbound probing.

Successful response (`200`):

```json
{
  "status": "ready",
  "provider": "github",
  "visibility": "public",
  "credential_used": "none",
  "default_branch": "main",
  "branches": ["main", "release"],
  "branches_truncated": false,
  "repository": {
    "name": "repo",
    "full_name": "org/repo",
    "description": "Example repository",
    "language": "TypeScript",
    "topics": ["react", "frontend"],
    "is_private": false
  },
  "category_suggestion": {
    "category": "web_application",
    "custom_category": null,
    "label": "Web Application",
    "reason": "Suggested from TypeScript, topic react, and repository description"
  }
}
```

- `credential_used`: `none | explicit_token | saved_token | github_connection`.
- `visibility`: `public` (confirmed public or anonymously readable) or
  `private` (confirmed private or accessible only with credentials).
- `category_suggestion` is `null` when no reliable signal exists.
- `repository` may be `null` for generic hosts where only git discovery is
  possible; `provider` is `github` or `git`.
- Empty repositories return `ready` with `branches: []`,
  `default_branch: null`, and no truncation.

Credential-required response (`200`):

```json
{
  "status": "credential_required",
  "reason": "authentication_required",
  "provider": "github"
}
```

Reasons: `authentication_required`, `access_denied`,
`github_reconnect_required`.

Unreachable response (`200`):

```json
{
  "status": "unreachable",
  "reason": "timeout"
}
```

Reasons: `timeout`, `network`, `rate_limited`, `provider_unavailable`.
Messages shown to users are owned by stable frontend copy per reason; backend
raw diagnostics are scrubbed and logged without tokens.

Inspection order for GitHub URLs:

1. parse strict canonical `github.com/{owner}/{repo}` shape (URL-encoded path
   segments; no query/fragment dependence);
2. call GitHub REST metadata endpoint using explicit token, project token, or
   owner's GitHub connection when available; otherwise anonymously;
3. classify public/private, private-or-unavailable, access denied, or
   unreachable;
4. run branch discovery with the same credential; a metadata success that
   cannot read git returns credential-required safely;
5. generate deterministic category suggestion from metadata.

For non-GitHub git URLs, run `git ls-remote` through the existing safe branch
discovery with an explicit/project token when supplied; anonymous success is
reported `public`/"Publicly accessible", auth-required failure
`authentication_required`, credential success `private`, and no GitHub
metadata/category suggestion unless clear repository-name cues apply.

OAuth tokens are only ever attached to requests for canonical `github.com`
hosts (or the fixed `api.github.com` endpoint). They are never sent to arbitrary
user-entered hosts.

The existing `POST /api/projects/repository/branches` endpoint remains
available and uses the shared credential resolver; new UI uses inspect.

### 3.2 Deterministic category suggestion

Evaluation uses normalized metadata signals (language, topics, description,
repository name). Ordered first-match rules:

1. **Infrastructure** — HCL/Terraform/Kubernetes/Helm/Pulumi/Ansible/
   CloudFormation signals or topics.
2. **Microservice** — explicit microservice/service-mesh topics or description
   cues.
3. **Mobile application** — Swift/Kotlin/Dart/Objective-C language or
   android/ios/flutter/react-native/mobile topics or description cues.
4. **Library/package** — SDK/library/package/NPM/PyPI/crate/NuGet topics or
   explicit description cues.
5. **API service** — API/REST/GraphQL/backend service topics or description
   cues, including common API frameworks (FastAPI, Django, Flask, Express,
   Spring Boot).
6. **Web application** — React/Vue/Angular/Svelte/Next.js/frontend/full-stack/
   website topics or description cues, or HTML/CSS language.
7. **Clear repository-name cues** — only explicit suffixes/tokens such as
   `-api`, `-webapp`, `-mobile`, `-infra`, `-sdk`, `-lib`, `-service`.
8. Otherwise `null` — no suggestion.

The `reason` names the actual matched signals. There is no AI call and no random
or confidence-score behavior. Suggestion never mutates scanner settings.

### 3.3 GitHub OAuth integration

New router mounted under `/api/integrations/github`. It is separate from the
existing GitHub App gate client and configuration.

Configuration (backend environment):

- `GITHUB_OAUTH_CLIENT_ID`
- `GITHUB_OAUTH_CLIENT_SECRET`
- `GITHUB_OAUTH_REDIRECT_URI` (must be an absolute URL; production requires
  HTTPS; exact callback registered in the GitHub OAuth App)

The feature is configured only when all three are non-empty and valid. Missing
or partial configuration keeps status `configured: false`; connect/list/start
endpoints return a safe 503 and the UI hides connect controls. `client_secret`
never leaves the backend. Add settings to `backend/config.py`,
`backend/.env.example`, and deployment/API documentation.

Fixed GitHub endpoints (`https://github.com/login/oauth/authorize`,
`https://github.com/login/oauth/access_token`,
`https://api.github.com`, `https://github.com/login/oauth/access_token` for
refresh) are constants in the OAuth client, with injectable HTTP transport for
tests. Outbound calls use timeouts, no automatic redirects, and scrubbed error
logging.

Endpoints:

- `GET /api/integrations/github/status` (authenticated, 60/min) — returns:

  ```json
  {
    "configured": true,
    "state": "disconnected",
    "connection": null,
    "dependent_projects": []
  }
  ```

  `state`: `disconnected | connected | needs_reauthorization`. When connected
  or needing reauthorization, `connection` contains only `login`,
  `avatar_url`, `connected_at`, and `scopes`. `dependent_projects` lists
  `{id, name}` for the user's projects with `credential_source ==
  "github_connection"`.

- `POST /api/integrations/github/connect` (authenticated, 10/min) — body
  `{ "return_to": "/projects/new" }`. Validates `return_to` against allowlisted
  relative app paths: `/projects/new`, `/settings?tab=api`, or
  `/project/{safeId}?tab=settings` (default `/projects/new`; reject absolute,
  protocol-relative, backslash, or fragment URLs). Generates 256-bit `state`
  and PKCE verifier, stores hashed state, encrypted verifier, user, return path,
  and 10-minute expiry, then returns `{ "authorize_url": "..." }` with
  `redirect_uri`, `scope=repo read:user offline_access`, `state`,
  `code_challenge`, and `code_challenge_method=S256`.

- `GET /api/integrations/github/callback` (no auth, 30/min) — reads `code`,
  `state`, and GitHub `error`. Atomically consumes state (must exist, be
  unexpired, single-use; binds to stored user/verifier/return path). On invalid
  state or GitHub denial, redirects to the frontend return path with
  `github=error&code=<allowlisted_code>`; no raw provider error text is
  reflected. On success, exchanges code server-side with client credentials,
  `redirect_uri`, and `code_verifier`, validates the token response, then calls
  `GET https://api.github.com/user` to verify identity. Required scope `repo`
  must be granted; otherwise reject with `insufficient_scope`. Store encrypted
  access/refresh tokens, expiry timestamps, scopes, and account identity
  (replacing any prior connection for that ONYX user). Redirect to frontend
  return path with `github=connected`. Callback errors use codes such as
  `access_denied`, `state_invalid`, `exchange_failed`, `insufficient_scope`,
  `unavailable`.

- `GET /api/integrations/github/repositories?page=1` (authenticated, 30/min) —
  requires active connection; calls GitHub `/user/repos` (owner, collaborator,
  organization member affiliations) with page size 50, using the decrypted
  token server-side. Returns `{ "items": [...], "page": 1, "has_more": true }`
  where items contain `id`, `full_name`, `html_url`, `description`,
  `private`, `default_branch`, `language`, `archived`, `updated_at`. Tokens are
  never included. GitHub 401 triggers one refresh attempt; persistent auth
  failure marks connection `needs_reauthorization` and returns a safe
  reconnect-required response. Rate-limit responses map to 429/retryable error.

- `POST /api/integrations/github/disconnect` (authenticated, 5/min) — body
  `{ "confirm": false }`. If dependent projects exist and `confirm` is false,
  returns 409 with safe dependent project list for confirmation. With `confirm:
  true`, attempts remote revocation first (best effort, bounded timeout):
  `DELETE https://api.github.com/applications/{client_id}/grant` with Basic auth
  (`client_id:client_secret`) and body `{ "access_token": ... }`; if access
  token is expired, refresh once before revoking. Local encrypted tokens and
  connection record are deleted regardless of remote outcome. Response includes
  `remote_revoked: bool`; false tells the user to revoke ONYX in GitHub
  settings. Dependent projects remain configured and fail safely until
  reconnect or token update.

Token refresh:

- Access tokens and refresh tokens are encrypted separately with `enc:v1:`.
- Refresh proactively when `access_token_expires_at` is within two minutes,
  or once on a GitHub 401.
- Refresh request uses `grant_type=refresh_token`, client credentials, and the
  encrypted refresh token. GitHub rotates refresh tokens; persist both new
  tokens and expiries atomically.
- Concurrency uses an atomic short lease/CAS on the connection document
  (`refresh_version` + lease expiry). Waiting requests reload the updated
  connection instead of refreshing the same token twice. A failure clears token
  material and sets `needs_reauthorization`; project/API surfaces show a
  reconnect-needed message, never a crash.
- If GitHub returns a non-expiring token and no refresh token, handle it as a
  valid active connection without assuming refresh capability. If the token is
  later rejected, transition to `needs_reauthorization`.

## 4. Security, Privacy, and Limits

- OAuth authorization uses server-generated single-use state, PKCE S256, exact
  configured redirect URI, and allowlisted relative post-auth paths.
- Callback has no bearer auth by design; it trusts only a valid unexpired state
  binding and server-side code exchange. The code and tokens are never logged.
- All OAuth API calls use fixed GitHub hosts, no automatic redirects, bounded
  timeouts, and scrubbed errors. User repository URLs use existing SSRF-safe
  validation and redirect-disabled git credential environments.
- Project tokens and OAuth tokens are encrypted at rest via the existing Fernet
  service. `SECRET_KEY` must stay stable across restarts; undecryptable values
  produce actionable re-entry/reconnect prompts.
- Project access checks apply to inspection (`project_id`), branch reuse,
  editing credentials, disconnect dependent list, and repository listing by
  user.
- OAuth connection tokens are used only for read operations against
  `github.com`; write paths reject connection-backed credentials.
- Rate limits: inspect 20/min, legacy branches 30/min, connect 10/min, callback
  30/min, repositories 30/min, disconnect 5/min, status 60/min. Requests remain
  bounded by existing git timeouts and HTTP timeouts.
- No token value is ever placed in responses, browser storage, URLs, logs,
  analytics, scan reports, or error messages. Tests assert redaction.

## 5. Configuration and Documentation

Update:

- `backend/config.py` — optional GitHub OAuth fields with validation and
  `configured` check; existing GitHub App settings untouched.
- `backend/.env.example` and, if it mirrors backend settings,
  `deploy/oracle/.env.example` — documented `GITHUB_OAUTH_*` variables with
  example redirect URI (`.../api/integrations/github/callback`) and note that
  partial config leaves the feature hidden.
- `docs/API.md` — project request/response additions, inspect endpoint states,
  and GitHub OAuth endpoints.
- `docs/DEPLOYMENT.md` / relevant setup docs — GitHub OAuth App creation steps,
  callback URL, scopes rationale, required env vars, disconnecting/revoking, and
  that ONYX never uses the connection for writes.
- Category custom value and credential-source response fields documented for
  API consumers.

## 6. Error and Honesty Rules

- Never label an unauthenticated 404 as definitely "Private".
- Never display raw provider errors, git output, stack traces, or credential
  values.
- Never show Connect GitHub as usable when OAuth is unconfigured.
- Never show "Connected" unless a server connection record is active and
  tokens decrypt.
- Never imply GitHub OAuth is fine-grained. State that `repo` is broad and that
  ONYX restricts its own use to reads; offer fine-grained PAT alternative.
- Never imply auto-scan-on-push works without webhook delivery; helper copy is
  specific.
- Never add controls for unwired fields.
- If category suggestion has no clear signal, show no suggestion rather than
  guessing.

## 7. Verification

Backend tests:

- encryption marker round-trip, legacy plaintext compatibility, no secret in
  responses/logs, update URL clearing, token replacement/removal, owner-only
  connection binding, write-operation rejection of connection credentials;
- inspect classification for public GitHub, private GitHub with token/connection,
  private-or-unavailable anonymous 404, denied credential, expired connection,
  unreachable/timeout/rate-limit, non-GitHub public/private, SSRF/blocked URL
  and embedded-credential rejection before network, empty repo, truncation at
  cap, default branch ordering, and redaction;
- deterministic category suggestion cases per rule, no-signal `null`, custom
  category validation/persistence/backward compatibility, template scanner
  defaults aligned;
- OAuth config gating, authorize URL (state/PKCE/scopes/redirect URI), state
  single-use/expiry/user binding/return-path allowlist, callback success/error/
  insufficient scope, identity verification, token encryption, refresh rotation
  and concurrency lease, refresh failure transitions, repository listing
  pagination/auth failure, disconnect confirmation, remote revocation success/
  failure behavior, and dependent-project reporting;
- scan clone plumbing passes resolved project credential safely, uses
  credential-isolated clone env, retains credential on default-branch retry,
  never stores token in scan report, and fails clearly when connection-backed
  credentials are unavailable;
- Beanie model registration test includes new documents.

Frontend tests (Vitest/RTL):

- `/projects/new` renders sections, sticky summary behavior, disabled reasons,
  and navigates to project details after create;
- source states: debounce, checking, public, private, credential required with
  token field only when needed, unreachable/retry, URL change clears prior
  state/token/selections;
- GitHub states: unconfigured hides Connect, disconnected starts OAuth,
  connected shows picker, needs-reauthorization prompts reconnect, repository
  list pagination/filter/select fills URL and runs inspect, connected callback
  success/error messages and query cleanup;
- branch combobox search/default marking/keyboard behavior, empty repo block,
  truncated manual entry;
- metadata autofill only when pristine, category suggestion only when
  untouched, custom category input/persistence, edit mode preservation, scanner
  defaults never toggled by category;
- edit-mode saved token masking/replace/remove, URL change credential clearing
  warning, settings form uses shared component, Projects New button routes to
  new page, duplicate edit modals no longer render;
- Settings GitHub card disconnect warning lists dependent projects and reports
  remote revocation outcome;
- accessibility roles/labels/aria-invalid/live regions and no focus stealing.

Repository checks:

- targeted backend and frontend tests, full relevant suites, lint, Prettier
  check, production frontend build, `npm audit`, and backend dependency checks
  per repository conventions.
- Browser verification with mocked GitHub OAuth/API responses for every state.
- Real public GitHub repository inspection if network access is available.
- Live deployment verification can confirm `/projects/new`, manual URL/token
  states, unconfigured GitHub fallback (Connect hidden), and healthy deployment.
  Live OAuth consent, private repository listing, refresh, and revocation are
  not verifiable in this environment without operator-provided GitHub OAuth App
  credentials and must be reported as unverified until configured.

## 8. Rollout, Compatibility, and Risks

- Existing projects remain readable. Missing `custom_category` defaults to
  `null`; missing `credential_source` is derived from stored token presence.
- Legacy `/api/projects/repository/branches` remains compatible. Existing
  project create/update clients that omit new credential controls keep their
  behavior except plaintext tokens are encrypted at rest.
- Existing plaintext project tokens are migrated by an idempotent maintenance
  script after deploy; the resolver keeps them usable during the transition.
  Migration needs database access and must be verified before claiming all
  stored tokens are encrypted.
- Connecting GitHub requires operator setup of a GitHub OAuth App and callback
  URL. Without it, the UI honestly hides the feature and manual URL/token entry
  works as before.
- GitHub OAuth `repo` grants broad GitHub permissions even though ONYX only
  uses it for reads; this is disclosed and documented.
- Refresh-token rotation race handling and disconnect revocation are covered by
  unit tests with mocked HTTP; live behavior depends on GitHub availability.
- Scanner clone credential plumbing touches background scan paths; focused and
  full scanning regression tests are required to avoid breaking existing scans.
- Removing old modal components could leave dead imports or stale entry points;
  build, lint, and UI tests must verify all project edit paths use the shared
  form.
- No database-destructive rollback is planned; new fields are additive and
  legacy documents continue to work. Do not log or copy migration token values
  into test artifacts or repository files.
