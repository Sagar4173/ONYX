# ONYX Production Remediation Plan

Date: 2026-12-07
Status: Completed in repository; deployment, backup-drill, and formal-pentest items remain blocked on external infrastructure.

## Objective

Remove mock/demo behavior from reachable API paths, close authentication and
data-isolation gaps, make frontend calls target real endpoints, and update
documentation/test counts to match verified reality.

## Workstreams

1. **API token authentication**
   - Accept API tokens through the same `Authorization: Bearer` path as JWTs.
   - Enforce token expiration, active user, scope, and IP allowlist.
   - Restrict API tokens to data-plane endpoints; management endpoints stay JWT-only.
   - Tests: `backend/tests/test_api_token_auth.py`.

2. **Enterprise security routes**
   - Require authentication on the whole router.
   - Enforce project/scan ownership on comparison, trends, and SBOM endpoints.
   - Replace local-filesystem SBOM input with validated repository URL/project/scan input.
   - Fix SBOM service call signature (current route passes unsupported kwargs).
   - Tests: `backend/tests/test_enterprise_security_routes.py`.

3. **Scan comparison service**
   - Replace random `_load_scan`/`_load_findings` data with `ScanReport` queries.
   - Implement latest-scan, branch, period, historical-fixed, and fix-history loaders.
   - Tests: `backend/tests/test_scan_comparison_service.py`.

4. **Security trends service**
   - Replace random/sample trend data with real `ScanReport` aggregation.
   - Scope aggregation by user/project IDs supplied by the route.
   - Compute current metrics, fixed/new counts, MTTR, compliance rate, and coverage from stored data.
   - Tests: `backend/tests/test_security_trends_service.py`.

5. **Advanced security routes**
   - Remove endpoints whose services do not implement the called method.
   - Fix working endpoints to call real service methods.
   - Replace mock pentest behavior with an explicit, authorized, passive HTTP security assessment.
   - Tests: `backend/tests/test_advanced_security_routes.py`.

6. **Frontend**
   - Point trends dashboard at `/api/enterprise-security/trends/dashboard`.
   - Surface the trends dashboard on the Analytics page instead of leaving it dead.
   - Remove dead/broken API client methods (`/api/v1/security/*`, nonexistent enterprise paths).
   - Keep scan comparison on the real `/enterprise-security/scans/compare` route.

7. **Cleanup and documentation**
   - Remove duplicate `GET /api/stats/public` definition.
   - Default to one worker unless external coordination is configured.
   - Update README test count, API docs, status, roadmap, and user guide.
   - Record live-deployment, backup-drill, and formal-pentest items as blocked, not done.

## Verification

- Targeted backend tests after each workstream.
- Full backend suite.
- Frontend tests, lint, production build.
- OpenAPI path/operation count and operation-ID uniqueness.
- Independent reviewer/security review before completion.

## Outcome

All in-repository workstreams are complete. The redundant
`/api/advanced-security` router and its mock pentest engine were retired rather
than reimplemented. Live deployment, backup/restore drills, and a formal
penetration test remain blocked on external infrastructure and access.
