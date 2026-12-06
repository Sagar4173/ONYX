# ML Model Persistence (Hydration) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. In this repository, Build owns implementation and executes tasks inline; `reviewer`/`security` subagents are used for independent review checkpoints (adaptation per AGENTS.md).

**Goal:** Reload the latest persisted IsolationForest at engine initialization so trained state survives backend restarts, then fix the UI copy that claims models reset.

**Architecture:** Add a fail-soft `_hydrate_persisted_model()` to `MLAnomalyDetectionEngine.__init__` that reads the latest `status='active'` row from the existing `ml_models` SQLite table, validates the artifact (path containment, structure, feature schema, shape), unpickles it, and populates the same in-memory shape training produces. No route changes; the dashboard's restart inconsistency resolves automatically.

**Tech Stack:** Python 3 / FastAPI / scikit-learn / sqlite3 / pickle / pytest (backend); React + Vitest (one copy assertion).

**Spec:** `docs/superpowers/specs/2026-10-19-ml-model-persistence-design.md` (approved 2026-10-19)

## Global Constraints

- OS: Windows, PowerShell 5.1 only (no bash/`&&`; chain with `;` or `cmd /c`).
- Backend tests: workdir `E:\Projects\ONYX\backend`, command `.\\.venv\\Scripts\\python.exe -m pytest`.
- Frontend: workdir `E:\Projects\ONYX\frontend`, commands via `cmd /c "npx vitest run <file>"`, `cmd /c "npx prettier --write <file>"` BEFORE `cmd /c "npx eslint <file>"`.
- Never `git push`. Commit per task only when its tests are green. LF→CRLF git warnings are normal.
- Do not touch `.superpowers/`; plans stay untracked (only gates docs are committed), matching Phases 1–5.
- TDD: failing test → verify RED → minimal implementation → verify GREEN → commit.
- Baseline gates at plan time: backend 720 passed, frontend 396/396 (58 files), lint 0 err / 10 warn, build exit 0.
- Flag semantics (design decision): hydration runs **only** when `settings.ml_isolation_forest_enabled` is true; disabled = dormant engine, untrained status.
- Copy string (exact): `The trained model is saved and reloaded on backend restart; retrain to incorporate new scan data.`

---

### Task 1: Hydration happy path + flag gate + artifact hygiene

**Files:**
- Modify: `backend/services/ai/ml_anomaly_detection_engine.py` (constant near top; `__init__` lines ~81-84; new methods after `__init__`; `_prepare_feature_matrix` lines ~459-464)
- Modify: `backend/tests/test_ml_engine.py` (imports lines 1-13; helpers after line 49; new tests after the train happy-path test)
- Modify: `backend/.gitignore` (append section)

**Interfaces:**
- Consumes: existing `MLAnomalyDetectionEngine(db_path, models_path)`, `train_anomaly_model()`, `MLModelMetrics`, `ml_models` table schema, `settings`.
- Produces: module constant `FEATURE_NAMES: list[str]` (canonical 6 names, exact order); method `_hydrate_persisted_model(self) -> None`; helper `_latest_active_model_row(self) -> Optional[tuple]` (9 columns: `model_id, model_type, training_data_size, last_trained, anomaly_rate, score_mean, score_std, feature_importance_json, model_file_path`); test helpers `_make_engine`, `_write_artifact`, `_insert_model_row`.

- [ ] **Step 1: Write the failing tests** — in `backend/tests/test_ml_engine.py`, extend the engine import block and add imports + helpers + 3 tests:

```python
# imports at top
import pickle

import numpy as np

# extend the existing services.ai.ml_anomaly_detection_engine import block:
from services.ai.ml_anomaly_detection_engine import (
    FEATURE_NAMES,
    MLAnomalyDetectionEngine,
    MLModelMetrics,
)
```

```python
# helpers (place after _train_settings)

def _make_engine(tmp_path, *, db_name="ml.db", models_name="models"):
    return MLAnomalyDetectionEngine(
        db_path=str(tmp_path / db_name), models_path=str(tmp_path / models_name)
    )


def _write_artifact(path, *, features=None, n_cols=6):
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler

    x = np.random.RandomState(0).rand(12, n_cols)
    scaler = StandardScaler().fit(x)
    model = IsolationForest(contamination=0.1, random_state=42).fit(scaler.transform(x))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(
            {
                "model": model,
                "scaler": scaler,
                "features": features if features is not None else list(FEATURE_NAMES),
            },
            f,
        )


def _insert_model_row(
    db_path,
    model_file_path,
    *,
    model_id="anomaly_model_test_000000",
    last_trained="2026-10-19T00:00:00+00:00",
    anomaly_rate=0.1,
    score_mean=-0.04,
    score_std=0.01,
    feature_importance_json="{}",
):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR REPLACE INTO ml_models "
        "(model_id, model_type, training_data_size, last_trained, feature_importance_json, "
        " model_file_path, status, anomaly_rate, score_mean, score_std) "
        "VALUES (?, 'IsolationForest', 40, ?, ?, ?, 'active', ?, ?, ?)",
        (
            model_id,
            last_trained,
            feature_importance_json,
            str(model_file_path),
            anomaly_rate,
            score_mean,
            score_std,
        ),
    )
    conn.commit()
    conn.close()
```

```python
# tests

async def test_train_then_restart_hydrates_model(tmp_path, monkeypatch):
    _train_settings(monkeypatch, min_scans=10)
    first = _make_engine(tmp_path)
    monkeypatch.setattr(first, "_collect_training_data", AsyncMock(return_value=_rows(40)))
    metrics = await first.train_anomaly_model()
    assert metrics is not None

    revived = _make_engine(tmp_path)

    assert "anomaly_detector" in revived.models
    entry = revived.models["anomaly_detector"]
    assert entry["metrics"].model_id == metrics.model_id
    assert entry["metrics"].training_data_size == 40
    assert entry["features"] == list(FEATURE_NAMES)
    sample = np.array([[row[k] for k in FEATURE_NAMES] for row in _rows(2)])
    assert entry["model"].predict(entry["scaler"].transform(sample)).shape == (2,)


async def test_no_hydration_when_disabled(tmp_path, monkeypatch):
    _train_settings(monkeypatch, min_scans=10)
    first = _make_engine(tmp_path)
    monkeypatch.setattr(first, "_collect_training_data", AsyncMock(return_value=_rows(40)))
    await first.train_anomaly_model()

    monkeypatch.setattr(settings, "ml_isolation_forest_enabled", False)
    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_no_hydration_without_row(tmp_path, monkeypatch):
    _train_settings(monkeypatch)

    engine = _make_engine(tmp_path)

    assert engine.models == {}
```

- [ ] **Step 2: Run tests to verify RED**

Run (workdir `backend`): `.\\.venv\\Scripts\\python.exe -m pytest tests/test_ml_engine.py -q`
Expected: `test_train_then_restart_hydrates_model` FAILS (`"anomaly_detector" not in revived.models`); the other two pass vacuously (they guard the new code path). Import of `FEATURE_NAMES` fails first → collection error is also acceptable RED evidence.

- [ ] **Step 3: Implement** — in `backend/services/ai/ml_anomaly_detection_engine.py`:

Add the module constant after the logger definition (near the top, before the dataclasses):

```python
FEATURE_NAMES = [
    "total_findings",
    "critical_ratio",
    "high_ratio",
    "avg_cvss_score",
    "unique_cwe_count",
    "findings_per_hour",
]
```

Hoist `_prepare_feature_matrix` to use it (replace the inline list):

```python
    def _prepare_feature_matrix(self, training_data: List[Dict[str, Any]]) -> Tuple[np.ndarray, List[str]]:
        """Prepare feature matrix for ML training"""
        feature_names = list(FEATURE_NAMES)
```

Call hydration at the end of `__init__` (before the final log line):

```python
        self._init_database()
        self._init_feature_extractors()
        self._hydrate_persisted_model()

        logger.info("🤖 ML Anomaly Detection Engine initialized")
```

Add the two new methods immediately after `__init__`:

```python
    def _latest_active_model_row(self):
        """Latest active model row (same ordering as the anomaly dashboard)."""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT model_id, model_type, training_data_size, last_trained,
                       anomaly_rate, score_mean, score_std, feature_importance_json,
                       model_file_path
                FROM ml_models WHERE status = 'active'
                ORDER BY last_trained DESC LIMIT 1
            ''')
            return cursor.fetchone()
        finally:
            conn.close()

    def _hydrate_persisted_model(self):
        """Reload the latest persisted model at init (fail-soft; never raises)."""
        from config import settings

        if not settings.ml_isolation_forest_enabled:
            return

        try:
            row = self._latest_active_model_row()
            if row is None:
                logger.info("No persisted ML model found; engine starts untrained")
                return

            (model_id, model_type, training_data_size, last_trained, anomaly_rate,
             score_mean, score_std, feature_importance_json, model_file_path) = row
            if not model_file_path or anomaly_rate is None or score_mean is None or score_std is None:
                logger.warning(
                    "Persisted model row %s lacks honest metrics or file path; skipping hydration",
                    model_id,
                )
                return

            artifact_path = Path(model_file_path).resolve()
            models_root = self.models_path.resolve()
            if models_root not in artifact_path.parents:
                logger.warning(
                    "Refusing to load model artifact outside %s: %s", models_root, artifact_path
                )
                return

            if not artifact_path.is_file():
                logger.warning("Model artifact missing for %s: %s", model_id, artifact_path)
                return

            with open(artifact_path, "rb") as f:
                artifact = pickle.load(f)

            if not isinstance(artifact, dict) or not {"model", "scaler", "features"} <= set(artifact):
                logger.warning(
                    "Model artifact %s has unexpected structure; skipping hydration", artifact_path
                )
                return

            features = artifact["features"]
            if list(features) != FEATURE_NAMES:
                logger.warning("Feature schema drift in %s; retrain required", artifact_path)
                return

            model = artifact["model"]
            scaler = artifact["scaler"]
            n_features = len(FEATURE_NAMES)
            if (
                getattr(scaler, "n_features_in_", None) != n_features
                or getattr(model, "n_features_in_", None) != n_features
            ):
                logger.warning("Feature shape mismatch in %s; retrain required", artifact_path)
                return

            metrics = MLModelMetrics(
                model_id=model_id,
                model_type=model_type or "IsolationForest",
                training_data_size=training_data_size or 0,
                anomaly_rate=float(anomaly_rate),
                score_mean=float(score_mean),
                score_std=float(score_std),
                last_trained=last_trained or "",
                feature_importance=json.loads(feature_importance_json) if feature_importance_json else {},
            )
            self.models["anomaly_detector"] = {
                "model": model, "scaler": scaler, "features": features, "metrics": metrics,
            }
            logger.info(
                "Hydrated persisted IsolationForest %s (%s training scans)",
                model_id,
                training_data_size,
            )
        except Exception:
            logger.exception("Failed to hydrate persisted ML model; engine starts untrained")
```

Append to `backend/.gitignore`:

```
# ML model artifacts (generated at runtime)
ml_models/
*.pkl
```

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_ml_engine.py -q`
Expected: all pass (was 12 tests in file; +3 new).

- [ ] **Step 5: Regression check for the constant hoist**

Run: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_ml_engine.py tests/test_ml_routes.py -q`
Expected: all pass.

- [ ] **Step 6: Commit**

```
git add backend/services/ai/ml_anomaly_detection_engine.py backend/tests/test_ml_engine.py backend/.gitignore
git commit -m "feat(ml-persistence): hydrate persisted IsolationForest on engine init"
```

---

### Task 2: Fail-soft hydration guards

**Files:**
- Modify: `backend/services/ai/ml_anomaly_detection_engine.py` (`_hydrate_persisted_model` only — the guards are already in the Task 1 code; this task locks them with tests)
- Modify: `backend/tests/test_ml_engine.py` (append 6 tests)

**Interfaces:**
- Consumes: Task 1 helpers `_make_engine`, `_write_artifact`, `_insert_model_row`.
- Produces: none new (behavioral guarantees only).

- [ ] **Step 1: Write the failing tests** — append:

```python
def test_missing_artifact_fails_soft(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    _insert_model_row(seed.db_path, tmp_path / "models" / "gone.pkl")

    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_corrupt_artifact_fails_soft(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    artifact = tmp_path / "models" / "corrupt.pkl"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"not a pickle")
    _insert_model_row(seed.db_path, artifact)

    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_refuses_artifact_outside_models_dir(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    outside = tmp_path / "elsewhere" / "evil.pkl"
    _write_artifact(outside)
    _insert_model_row(seed.db_path, outside)

    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_refuses_feature_schema_drift(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    artifact = tmp_path / "models" / "drifted.pkl"
    _write_artifact(artifact, features=["total_findings"])
    _insert_model_row(seed.db_path, artifact)

    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_refuses_feature_shape_mismatch(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    artifact = tmp_path / "models" / "shape.pkl"
    _write_artifact(artifact, n_cols=3)
    _insert_model_row(seed.db_path, artifact)

    revived = _make_engine(tmp_path)

    assert revived.models == {}


def test_skips_legacy_row_without_honest_metrics(tmp_path, monkeypatch):
    _train_settings(monkeypatch)
    seed = _make_engine(tmp_path)
    artifact = tmp_path / "models" / "legacy.pkl"
    _write_artifact(artifact)
    _insert_model_row(
        seed.db_path, artifact, anomaly_rate=None, score_mean=None, score_std=None
    )

    revived = _make_engine(tmp_path)

    assert revived.models == {}
```

- [ ] **Step 2: Run tests to verify RED**

Run: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_ml_engine.py -q -k "fails_soft or refuses or legacy"`
Expected: **`test_refuses_artifact_outside_models_dir` FAILS** (if the containment guard is present from Task 1 this may pass; if so, temporarily comment the guard out, witness the failure, restore it — or accept GREEN if Task 1 was executed exactly as written and treat this as the regression lock). `test_missing_artifact_fails_soft` and `test_skips_legacy_row_without_honest_metrics` also legitimately fail if their guards are absent. `test_corrupt_artifact_fails_soft` fails if the broad `except Exception` is absent. Exactly which fail depends on Task 1 execution; **at least one must fail** for valid RED. If all pass, delete one guard from the implementation, rerun to see the corresponding test fail, restore, and rerun.

- [ ] **Step 3: Confirm guards present** — verify each of these exists in `_hydrate_persisted_model` (add any missing): empty-path/NULL-metrics skip; containment check; `is_file()` check; structure check; feature-list equality; `n_features_in_` check on both objects; `except Exception` wrapper.

- [ ] **Step 4: Run tests to verify GREEN**

Run: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_ml_engine.py -q`
Expected: all pass (18 tests in file).

- [ ] **Step 5: Commit**

```
git add backend/tests/test_ml_engine.py backend/services/ai/ml_anomaly_detection_engine.py
git commit -m "feat(ml-persistence): fail-soft guards for model hydration"
```

---

### Task 3: Status panel copy reflects persistence

**Files:**
- Modify: `frontend/src/components/admin/MLStatusPanel.jsx:66-68`
- Test: `frontend/src/components/admin/MLStatusPanel.test.jsx:66-72`

**Interfaces:**
- Consumes: nothing new.
- Produces: nothing consumed by later tasks.

- [ ] **Step 1: Update the test first (RED)** — replace the lifecycle test:

```jsx
  it("documents the persisted model lifecycle", () => {
    render(<MLStatusPanel status={baseStatus} />);

    expect(
      screen.getByText(
        /The trained model is saved and reloaded on backend restart; retrain to incorporate new scan data\./
      )
    ).toBeInTheDocument();
  });
```

- [ ] **Step 2: Run to verify RED**

Run (workdir `frontend`): `cmd /c "npx vitest run src/components/admin/MLStatusPanel.test.jsx 2>&1"`
Expected: 1 failed (old copy text).

- [ ] **Step 3: Update the JSX copy**

```jsx
      <p className="text-xs text-gray-500">
        The trained model is saved and reloaded on backend restart; retrain to incorporate new scan
        data.
      </p>
```

- [ ] **Step 4: Verify GREEN + format + lint**

```
cmd /c "npx vitest run src/components/admin/MLStatusPanel.test.jsx 2>&1"
cmd /c "npx prettier --write src/components/admin/MLStatusPanel.jsx src/components/admin/MLStatusPanel.test.jsx"
cmd /c "npx eslint src/components/admin/MLStatusPanel.jsx src/components/admin/MLStatusPanel.test.jsx"
```

Expected: 5/5 pass; prettier `(unchanged)` or rewrites; eslint exit 0 with no output.

- [ ] **Step 5: Commit**

```
git add frontend/src/components/admin/MLStatusPanel.jsx frontend/src/components/admin/MLStatusPanel.test.jsx
git commit -m "fix(ml-ui): status panel copy documents model persistence"
```

---

### Task 4: Gates, live QA, gates doc

**Files:**
- Create: `docs/superpowers/plans/2026-10-19-ml-model-persistence-gates.md`
- Create (temp, outside repo): `$env:TEMP\opencode\onyx-qa-scan-count.py`
- Temporarily edit then restore: `backend/.env` (ML flag + min scans only)

**Interfaces:**
- Consumes: all prior tasks.
- Produces: the committed gates record for track closure.

- [ ] **Step 1: Full automated gates**

```
# workdir backend
.\\.venv\\Scripts\\python.exe -m pytest -q          # expect 729 passed (720 + 9 new)
# workdir frontend
cmd /c "npx vitest run 2>&1"                        # expect 396/396 (58 files)
cmd /c "npm run lint 2>&1"                          # expect 0 errors / 10 warnings
cmd /c "npm run build 2>&1"                         # expect exit 0
cmd /c "npx prettier --check src/components/admin/MLStatusPanel.jsx src/components/admin/MLStatusPanel.test.jsx"
```

- [ ] **Step 2: Count completed scans** — write `$env:TEMP\opencode\onyx-qa-scan-count.py`:

```python
import asyncio
import sys

sys.path.insert(0, r"E:\Projects\ONYX\backend")

from dotenv import load_dotenv

load_dotenv(r"E:\Projects\ONYX\backend\.env")

from database import init_database
from models.base import ScanStatus
from models.report import ScanReport


async def main():
    await init_database()
    reports = await ScanReport.find(ScanReport.status == ScanStatus.COMPLETED).to_list()
    print(f"completed reports: {len(reports)}")


asyncio.run(main())
```

Run (workdir `backend`): `.\\.venv\\Scripts\\python.exe "$env:TEMP\opencode\onyx-qa-scan-count.py"`

- [ ] **Step 3: Live QA** — temporarily set in `backend/.env`: `ML_ISOLATION_FOREST_ENABLED=true` and `ML_MIN_TRAINING_SCANS` to the counted N (if N is 0, seed or record the blocker and stop this step). Restart the backend. If the running uvicorn process cannot be restarted from this session, ask the user to restart it. Then in the browser (login `qa.admin@example.com` / `<redacted>`):
  1. `/admin/ml` → status shows Enabled; click **Train Model** → success toast + metrics; note the `Model ID`.
  2. Restart the backend again.
  3. Reload `/admin/ml` → status shows **Trained** with the **same** `Model ID` (no retrain), anomalies section reports active alerts state (not `training_required`).
  4. `git status --short` → no `backend/ml_models/` or `*.pkl` entries.
  5. Restore the two `.env` lines to their original values; restart backend.

- [ ] **Step 4: Write the gates doc** (`docs/superpowers/plans/2026-10-19-ml-model-persistence-gates.md`) in the established format: date/branch/commits header; automated gates table (command / expected / actual / status); live QA walkthrough with the scan count, temporary env values, model_id before/after restart, gitignore proof; risks/notes from the spec; closure note that a `security` subagent review runs as the final checkpoint.

- [ ] **Step 5: Commit**

```
git add docs/superpowers/plans/2026-10-19-ml-model-persistence-gates.md
git commit -m "docs: ML persistence gates and live QA record"
```

- [ ] **Step 6: Security review checkpoint** — dispatch the `security` subagent over the track diff (`3685d16..HEAD`); record findings in the gates doc as an addendum; apply any required fixes with tests, then commit.

---

## Self-Review

**1. Spec coverage:** hydration trigger (T1), load steps/guards incl. containment + drift + shape + fail-soft (T1/T2), effects on status/dashboard (T1 round-trip test exercises the same in-memory shape the routes read), UI copy (T3), gitignore (T1), testing list items 1–9 (T1: items 1–3; T2: items 4–8; T3: item 9), acceptance gates + live QA + security review (T4). No gaps.

**2. Placeholder scan:** no TBDs; every code step has complete code; RED evidence is explicit (including the "if all pass, un-comment-witness-restore" procedure where guard coverage overlaps Task 1).

**3. Type consistency:** `FEATURE_NAMES` (list, exact order) used in engine + tests; `_make_engine`/`_write_artifact`/`_insert_model_row` signatures identical across tasks; row tuple order (9 columns) matches `_latest_active_model_row` SELECT and the unpacking in `_hydrate_persisted_model`; `models["anomaly_detector"]` shape `{model, scaler, features, metrics}` matches `train_anomaly_model` and the routes' read (`active["metrics"]`).
