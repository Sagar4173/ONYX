diff --git a/frontend/src/components/admin/MLAnomaliesPanel.jsx b/frontend/src/components/admin/MLAnomaliesPanel.jsx
new file mode 100644
index 0000000..153f0df
--- /dev/null
+++ b/frontend/src/components/admin/MLAnomaliesPanel.jsx
@@ -0,0 +1,69 @@
+import { Badge, SeverityBadge, EmptyState } from "../ui/StyleComponents";
+import { AIStateBlock } from "../common/AIStateBlock";
+import { BeakerIcon, BellAlertIcon } from "@heroicons/react/24/outline";
+
+const MLAnomaliesPanel = ({ data }) => {
+  if (data.anomaly_detection_status === "degraded") {
+    return (
+      <AIStateBlock
+        variant="degraded"
+        title="Anomaly detection unavailable"
+        description={data.error}
+      />
+    );
+  }
+
+  if (data.anomaly_detection_status === "training_required") {
+    return (
+      <EmptyState
+        icon={BeakerIcon}
+        title="No model trained yet"
+        description="Train a model to enable anomaly alerts."
+      />
+    );
+  }
+
+  const statistics = Object.entries(data.alert_statistics || {});
+
+  return (
+    <div className="space-y-4">
+      <div className="flex flex-wrap items-center gap-2">
+        <span className="text-sm text-gray-400">
+          {data.total_recent_alerts} alerts in the last 7 days
+        </span>
+        {statistics.map(([severity, count]) => (
+          <Badge key={severity} variant={severity.toLowerCase()}>
+            {`${severity} ${count}`}
+          </Badge>
+        ))}
+      </div>
+
+      {data.recent_alerts.length === 0 ? (
+        <EmptyState
+          icon={BellAlertIcon}
+          title="No anomalies detected in the last 7 days"
+          description="The model has not flagged any unusual scan activity."
+        />
+      ) : (
+        <ul className="divide-y divide-gray-700/50 bg-gray-800/50 border border-gray-700/50 rounded-xl">
+          {data.recent_alerts.map((alert) => (
+            <li key={alert.alert_id} className="p-4 space-y-1">
+              <div className="flex items-center justify-between gap-3">
+                <div className="flex items-center gap-2">
+                  <SeverityBadge severity={alert.severity} />
+                  <span className="text-sm font-medium text-white">{alert.anomaly_type}</span>
+                </div>
+                <span className="text-xs text-gray-500">
+                  {new Date(alert.timestamp).toLocaleString()}
+                </span>
+              </div>
+              <p className="text-sm text-gray-400">{alert.description}</p>
+            </li>
+          ))}
+        </ul>
+      )}
+    </div>
+  );
+};
+
+export default MLAnomaliesPanel;
diff --git a/frontend/src/components/admin/MLAnomaliesPanel.test.jsx b/frontend/src/components/admin/MLAnomaliesPanel.test.jsx
new file mode 100644
index 0000000..d2b75e0
--- /dev/null
+++ b/frontend/src/components/admin/MLAnomaliesPanel.test.jsx
@@ -0,0 +1,99 @@
+import { describe, it, expect } from "vitest";
+import { render, screen } from "@testing-library/react";
+import MLAnomaliesPanel from "./MLAnomaliesPanel";
+
+const ACTIVE_DATA = {
+  recent_alerts: [
+    {
+      alert_id: "a1",
+      anomaly_type: "severity_spike",
+      severity: "CRITICAL",
+      description: "Critical findings spiked 3x",
+      timestamp: "2026-10-17 10:30:00",
+    },
+    {
+      alert_id: "a2",
+      anomaly_type: "frequency_anomaly",
+      severity: "HIGH",
+      description: "Scan frequency doubled",
+      timestamp: "2026-10-16 09:00:00",
+    },
+  ],
+  alert_statistics: { CRITICAL: 2, HIGH: 1 },
+  active_model: {
+    model_id: "m1",
+    model_type: "isolation_forest",
+    training_data_size: 120,
+    last_trained: "2026-10-18 08:00:00",
+    anomaly_rate: 0.08,
+    score_mean: -0.04,
+    score_std: 0.01,
+  },
+  total_recent_alerts: 3,
+  anomaly_detection_status: "active",
+};
+
+describe("MLAnomaliesPanel", () => {
+  it("renders the degraded state with the error detail", () => {
+    render(
+      <MLAnomaliesPanel
+        data={{
+          recent_alerts: [],
+          alert_statistics: {},
+          active_model: null,
+          total_recent_alerts: 0,
+          anomaly_detection_status: "degraded",
+          error: "no such table: anomaly_alerts",
+        }}
+      />
+    );
+
+    expect(screen.getByText("Anomaly detection unavailable")).toBeInTheDocument();
+    expect(screen.getByText("no such table: anomaly_alerts")).toBeInTheDocument();
+  });
+
+  it("renders the not-trained empty state", () => {
+    render(
+      <MLAnomaliesPanel
+        data={{
+          recent_alerts: [],
+          alert_statistics: {},
+          active_model: null,
+          total_recent_alerts: 0,
+          anomaly_detection_status: "training_required",
+        }}
+      />
+    );
+
+    expect(screen.getByText("No model trained yet")).toBeInTheDocument();
+    expect(screen.getByText("Train a model to enable anomaly alerts.")).toBeInTheDocument();
+  });
+
+  it("renders alert rows with severity, type, description, and timestamp", () => {
+    render(<MLAnomaliesPanel data={ACTIVE_DATA} />);
+
+    expect(screen.getByText("severity_spike")).toBeInTheDocument();
+    expect(screen.getByText("Critical findings spiked 3x")).toBeInTheDocument();
+    expect(screen.getByText("frequency_anomaly")).toBeInTheDocument();
+    expect(screen.getByText("Scan frequency doubled")).toBeInTheDocument();
+    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
+    expect(screen.getByText("HIGH")).toBeInTheDocument();
+    expect(screen.getByText(new Date("2026-10-17 10:30:00").toLocaleString())).toBeInTheDocument();
+  });
+
+  it("renders the statistics and total count", () => {
+    render(<MLAnomaliesPanel data={ACTIVE_DATA} />);
+
+    expect(screen.getByText("3 alerts in the last 7 days")).toBeInTheDocument();
+    expect(screen.getByText("CRITICAL 2")).toBeInTheDocument();
+    expect(screen.getByText("HIGH 1")).toBeInTheDocument();
+  });
+
+  it("renders an empty state when there are no recent alerts", () => {
+    render(
+      <MLAnomaliesPanel data={{ ...ACTIVE_DATA, recent_alerts: [], total_recent_alerts: 0 }} />
+    );
+
+    expect(screen.getByText("No anomalies detected in the last 7 days")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/admin/MLStatusPanel.jsx b/frontend/src/components/admin/MLStatusPanel.jsx
new file mode 100644
index 0000000..5c0d8c7
--- /dev/null
+++ b/frontend/src/components/admin/MLStatusPanel.jsx
@@ -0,0 +1,73 @@
+import { MetricCard, EmptyState } from "../ui/StyleComponents";
+import { BeakerIcon, CpuChipIcon, ServerStackIcon } from "@heroicons/react/24/outline";
+
+const MLStatusPanel = ({ status }) => {
+  const model = status.active_model;
+
+  return (
+    <div className="space-y-4">
+      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
+        <MetricCard
+          title="Isolation Forest"
+          value={status.isolation_forest_enabled ? "Enabled" : "Disabled"}
+          icon={ServerStackIcon}
+          color={status.isolation_forest_enabled ? "green" : "red"}
+        />
+        <MetricCard
+          title="scikit-learn"
+          value={status.sklearn_available ? "Available" : "Unavailable"}
+          icon={CpuChipIcon}
+          color={status.sklearn_available ? "green" : "red"}
+        />
+        <MetricCard
+          title="Model"
+          value={status.model_trained ? "Trained" : "Not trained"}
+          icon={BeakerIcon}
+          color={status.model_trained ? "green" : "yellow"}
+        />
+      </div>
+
+      <p className="text-sm text-gray-400">
+        Minimum {status.min_training_scans} scans within the last {status.training_window_days} days
+        required to train.
+      </p>
+
+      {model ? (
+        <div className="bg-gray-800/50 border border-gray-700/50 rounded-xl p-4 grid grid-cols-2 lg:grid-cols-4 gap-4">
+          <div>
+            <p className="text-xs text-gray-500">Model ID</p>
+            <p className="text-sm text-white font-medium break-all">{model.model_id}</p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Training data</p>
+            <p className="text-sm text-white font-medium">{model.training_data_size} scans</p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Anomaly rate</p>
+            <p className="text-sm text-white font-medium">
+              {(model.anomaly_rate * 100).toFixed(2)}%
+            </p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Last trained</p>
+            <p className="text-sm text-white font-medium">
+              {model.last_trained ? new Date(model.last_trained).toLocaleString() : "ΓÇö"}
+            </p>
+          </div>
+        </div>
+      ) : (
+        <EmptyState
+          icon={BeakerIcon}
+          title="No model trained yet"
+          description="Train a model to enable anomaly detection."
+        />
+      )}
+
+      <p className="text-xs text-gray-500">
+        Model state is in-memory and resets on backend restart until retrained.
+      </p>
+    </div>
+  );
+};
+
+export default MLStatusPanel;
diff --git a/frontend/src/components/admin/MLStatusPanel.test.jsx b/frontend/src/components/admin/MLStatusPanel.test.jsx
new file mode 100644
index 0000000..b58bfd3
--- /dev/null
+++ b/frontend/src/components/admin/MLStatusPanel.test.jsx
@@ -0,0 +1,73 @@
+import { describe, it, expect } from "vitest";
+import { render, screen } from "@testing-library/react";
+import MLStatusPanel from "./MLStatusPanel";
+
+const baseStatus = {
+  isolation_forest_enabled: true,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: true,
+  sklearn_available: true,
+  active_model: {
+    model_id: "iso-forest-abc123",
+    training_data_size: 120,
+    anomaly_rate: 0.0833,
+    last_trained: "2026-10-18T12:00:00Z",
+  },
+};
+
+describe("MLStatusPanel", () => {
+  it("shows enabled flag states and the training gate line", () => {
+    render(<MLStatusPanel status={baseStatus} />);
+
+    expect(screen.getByText("Enabled")).toBeInTheDocument();
+    expect(screen.getByText("Available")).toBeInTheDocument();
+    expect(screen.getByText("Trained")).toBeInTheDocument();
+    expect(
+      screen.getByText(/Minimum 30 scans within the last 90 days required to train/)
+    ).toBeInTheDocument();
+  });
+
+  it("shows disabled flag states", () => {
+    render(
+      <MLStatusPanel
+        status={{
+          ...baseStatus,
+          isolation_forest_enabled: false,
+          sklearn_available: false,
+          model_trained: false,
+          active_model: null,
+        }}
+      />
+    );
+
+    expect(screen.getByText("Disabled")).toBeInTheDocument();
+    expect(screen.getByText("Unavailable")).toBeInTheDocument();
+    expect(screen.getByText("Not trained")).toBeInTheDocument();
+  });
+
+  it("renders the active model summary with formatted anomaly rate", () => {
+    render(<MLStatusPanel status={baseStatus} />);
+
+    expect(screen.getByText("iso-forest-abc123")).toBeInTheDocument();
+    expect(screen.getByText("120 scans")).toBeInTheDocument();
+    expect(screen.getByText("8.33%")).toBeInTheDocument();
+    expect(
+      screen.getByText(new Date(baseStatus.active_model.last_trained).toLocaleString())
+    ).toBeInTheDocument();
+  });
+
+  it("shows an empty state when no model is trained", () => {
+    render(<MLStatusPanel status={{ ...baseStatus, model_trained: false, active_model: null }} />);
+
+    expect(screen.getByText("No model trained yet")).toBeInTheDocument();
+  });
+
+  it("documents the in-memory model lifecycle", () => {
+    render(<MLStatusPanel status={baseStatus} />);
+
+    expect(
+      screen.getByText(/Model state is in-memory and resets on backend restart until retrained\./)
+    ).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/admin/MLTrainPanel.jsx b/frontend/src/components/admin/MLTrainPanel.jsx
new file mode 100644
index 0000000..298a89a
--- /dev/null
+++ b/frontend/src/components/admin/MLTrainPanel.jsx
@@ -0,0 +1,97 @@
+import { useState } from "react";
+import { useMutation, useQueryClient } from "@tanstack/react-query";
+import toast from "react-hot-toast";
+import { Button, AnimatedCounter } from "../ui/StyleComponents";
+import { AIStateBlock } from "../common/AIStateBlock";
+import { mlAPI } from "../../services/api";
+import { BeakerIcon } from "@heroicons/react/24/outline";
+
+const MLTrainPanel = ({ status }) => {
+  const queryClient = useQueryClient();
+  const [metrics, setMetrics] = useState(null);
+  const [gateBlocked, setGateBlocked] = useState(null);
+
+  const mutation = useMutation({
+    mutationFn: mlAPI.train,
+    onSuccess: (data) => {
+      setMetrics(data);
+      setGateBlocked(null);
+      toast.success("Model trained");
+      queryClient.invalidateQueries({ queryKey: ["ml-status"] });
+      queryClient.invalidateQueries({ queryKey: ["ml-anomalies"] });
+    },
+    onError: (error) => {
+      if (error.response?.status === 409) {
+        setGateBlocked(error.response.data?.detail || "Training is currently unavailable.");
+        return;
+      }
+      toast.error(error.response?.data?.detail || "Training failed");
+    },
+  });
+
+  const flagDisabled = !status.isolation_forest_enabled;
+  const sklearnDisabled = !status.sklearn_available;
+  const disabled = flagDisabled || sklearnDisabled || mutation.isPending || Boolean(gateBlocked);
+  const disabledReason = flagDisabled
+    ? "Isolation Forest is disabled on the server (ML_ISOLATION_FOREST_ENABLED=false)"
+    : sklearnDisabled
+      ? "scikit-learn is not installed on the server"
+      : undefined;
+
+  return (
+    <div className="space-y-4">
+      <Button
+        onClick={() => mutation.mutate()}
+        disabled={disabled}
+        isLoading={mutation.isPending}
+        title={disabledReason}
+        leftIcon={<BeakerIcon className="w-5 h-5" />}
+      >
+        Train Model
+      </Button>
+
+      {mutation.isPending && (
+        <p className="text-sm text-gray-400">Training modelΓÇª this may take a few minutes.</p>
+      )}
+
+      {gateBlocked && (
+        <div className="space-y-2">
+          <AIStateBlock variant="disabled" title="Training unavailable" description={gateBlocked} />
+          <p className="text-sm text-gray-400">
+            Requires at least {status.min_training_scans} scans within the last{" "}
+            {status.training_window_days} days.
+          </p>
+        </div>
+      )}
+
+      {metrics && (
+        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 bg-gray-800/50 border border-gray-700/50 rounded-xl p-4">
+          <div>
+            <p className="text-xs text-gray-500">Anomaly rate</p>
+            <p className="text-lg font-bold text-white">
+              <AnimatedCounter value={metrics.anomaly_rate * 100} decimals={2} suffix="%" />
+            </p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Score mean</p>
+            <p className="text-lg font-bold text-white">
+              <AnimatedCounter value={metrics.score_mean} decimals={4} />
+            </p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Score std</p>
+            <p className="text-lg font-bold text-white">
+              <AnimatedCounter value={metrics.score_std} decimals={4} />
+            </p>
+          </div>
+          <div>
+            <p className="text-xs text-gray-500">Training scans</p>
+            <p className="text-lg font-bold text-white">{metrics.training_data_size}</p>
+          </div>
+        </div>
+      )}
+    </div>
+  );
+};
+
+export default MLTrainPanel;
diff --git a/frontend/src/components/admin/MLTrainPanel.test.jsx b/frontend/src/components/admin/MLTrainPanel.test.jsx
new file mode 100644
index 0000000..fbbe502
--- /dev/null
+++ b/frontend/src/components/admin/MLTrainPanel.test.jsx
@@ -0,0 +1,162 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { render, screen, waitFor } from "@testing-library/react";
+import userEvent from "@testing-library/user-event";
+import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
+
+vi.mock("../../services/api", () => ({
+  mlAPI: { train: vi.fn(), getStatus: vi.fn(), getAnomalies: vi.fn() },
+}));
+vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
+
+import { mlAPI } from "../../services/api";
+import toast from "react-hot-toast";
+import MLTrainPanel from "./MLTrainPanel";
+
+const baseStatus = {
+  isolation_forest_enabled: true,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: false,
+  sklearn_available: true,
+  active_model: null,
+};
+
+const TRAIN_RESULT = {
+  model_id: "m-1",
+  training_data_size: 120,
+  anomaly_rate: 0.0833,
+  score_mean: -0.0412,
+  score_std: 0.0119,
+  last_trained: "2026-10-18T12:00:00Z",
+};
+
+const originalMatchMedia = window.matchMedia;
+
+function renderPanel(status = baseStatus, client) {
+  const qc =
+    client ||
+    new QueryClient({
+      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
+    });
+  return render(
+    <QueryClientProvider client={qc}>
+      <MLTrainPanel status={status} />
+    </QueryClientProvider>
+  );
+}
+
+beforeEach(() => {
+  vi.clearAllMocks();
+  window.matchMedia = vi.fn().mockImplementation((media) => ({
+    matches: true,
+    media,
+    onchange: null,
+    addEventListener: () => {},
+    removeEventListener: () => {},
+    addListener: () => {},
+    removeListener: () => {},
+  }));
+});
+
+afterEach(() => {
+  window.matchMedia = originalMatchMedia;
+});
+
+describe("MLTrainPanel", () => {
+  it("disables training when isolation forest is off", () => {
+    renderPanel({ ...baseStatus, isolation_forest_enabled: false });
+
+    const button = screen.getByRole("button", { name: /train model/i });
+    expect(button).toBeDisabled();
+    expect(button.getAttribute("title")).toContain("ML_ISOLATION_FOREST_ENABLED");
+  });
+
+  it("disables training when scikit-learn is unavailable", () => {
+    renderPanel({ ...baseStatus, sklearn_available: false });
+
+    const button = screen.getByRole("button", { name: /train model/i });
+    expect(button).toBeDisabled();
+    expect(button.getAttribute("title")).toContain("scikit-learn");
+  });
+
+  it("calls the train endpoint when ready", async () => {
+    mlAPI.train.mockReturnValue(new Promise(() => {}));
+    const user = userEvent.setup();
+    renderPanel();
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    expect(mlAPI.train).toHaveBeenCalledTimes(1);
+  });
+
+  it("shows a pending state while training", async () => {
+    mlAPI.train.mockReturnValue(new Promise(() => {}));
+    const user = userEvent.setup();
+    renderPanel();
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    expect(await screen.findByText(/Training model/)).toBeInTheDocument();
+    expect(screen.getByRole("button")).toBeDisabled();
+  });
+
+  it("renders honest metrics after training", async () => {
+    mlAPI.train.mockResolvedValue(TRAIN_RESULT);
+    const user = userEvent.setup();
+    renderPanel();
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    expect(await screen.findByText("8.33%")).toBeInTheDocument();
+    expect(screen.getByText("-0.0412")).toBeInTheDocument();
+    expect(screen.getByText("0.0119")).toBeInTheDocument();
+    expect(screen.getByText("120")).toBeInTheDocument();
+    expect(toast.success).toHaveBeenCalled();
+  });
+
+  it("invalidates status and anomalies queries after success", async () => {
+    mlAPI.train.mockResolvedValue(TRAIN_RESULT);
+    const client = new QueryClient({
+      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
+    });
+    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
+    const user = userEvent.setup();
+    renderPanel(baseStatus, client);
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["ml-status"] }));
+    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["ml-anomalies"] });
+  });
+
+  it("explains a 409 gate instead of surfacing an error", async () => {
+    mlAPI.train.mockRejectedValue({
+      response: {
+        status: 409,
+        data: { detail: "Training skipped: insufficient scan history or sklearn unavailable" },
+      },
+    });
+    const user = userEvent.setup();
+    renderPanel();
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    expect(await screen.findByText(/insufficient scan history/)).toBeInTheDocument();
+    expect(screen.getByText(/30 scans within the last 90 days/)).toBeInTheDocument();
+    expect(toast.error).not.toHaveBeenCalled();
+    expect(screen.getByRole("button", { name: /train model/i })).toBeDisabled();
+  });
+
+  it("surfaces other failures and allows retry", async () => {
+    mlAPI.train.mockRejectedValueOnce({
+      response: { status: 500, data: { detail: "Boom" } },
+    });
+    const user = userEvent.setup();
+    renderPanel();
+
+    await user.click(screen.getByRole("button", { name: /train model/i }));
+
+    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Boom"));
+    expect(screen.getByRole("button", { name: /train model/i })).toBeEnabled();
+  });
+});
diff --git a/frontend/src/components/common/CommandPalette.jsx b/frontend/src/components/common/CommandPalette.jsx
index da50f4a..6a4d4de 100644
--- a/frontend/src/components/common/CommandPalette.jsx
+++ b/frontend/src/components/common/CommandPalette.jsx
@@ -18,6 +18,12 @@ const defaultActions = [
   { id: "nav-users", label: "Go to User Management", category: "Navigation", path: "/users" },
   { id: "nav-settings", label: "Go to Settings", category: "Navigation", path: "/settings" },
   { id: "nav-admin", label: "Go to Admin Dashboard", category: "Navigation", path: "/admin" },
+  {
+    id: "nav-ml-dashboard",
+    label: "Go to ML Dashboard",
+    category: "Navigation",
+    path: "/admin/ml",
+  },
 ];
 
 export const CommandPalette = ({ isOpen, onClose }) => {
diff --git a/frontend/src/components/common/CommandPalette.test.jsx b/frontend/src/components/common/CommandPalette.test.jsx
new file mode 100644
index 0000000..9f11cc8
--- /dev/null
+++ b/frontend/src/components/common/CommandPalette.test.jsx
@@ -0,0 +1,35 @@
+import { describe, it, expect, vi, beforeEach } from "vitest";
+import { render, screen } from "@testing-library/react";
+import { MemoryRouter } from "react-router-dom";
+import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
+
+vi.mock("../../services/api", () => ({
+  projectsAPI: { list: vi.fn() },
+}));
+
+import { projectsAPI } from "../../services/api";
+import { CommandPalette } from "./CommandPalette";
+
+function renderPalette() {
+  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
+  return render(
+    <MemoryRouter>
+      <QueryClientProvider client={client}>
+        <CommandPalette isOpen onClose={vi.fn()} />
+      </QueryClientProvider>
+    </MemoryRouter>
+  );
+}
+
+beforeEach(() => {
+  vi.clearAllMocks();
+  projectsAPI.list.mockResolvedValue({ data: { projects: [] } });
+});
+
+describe("CommandPalette navigation actions", () => {
+  it("offers navigation to the ML Dashboard", async () => {
+    renderPalette();
+
+    expect(await screen.findByText("Go to ML Dashboard")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/config/index.js b/frontend/src/config/index.js
deleted file mode 100644
index a84cb81..0000000
--- a/frontend/src/config/index.js
+++ /dev/null
@@ -1,5 +0,0 @@
-/**
- * Config Index
- * Export all configuration modules
- */
-export { navigation, getNavigationByCategory } from "./navigation";
diff --git a/frontend/src/config/navigation.js b/frontend/src/config/navigation.js
deleted file mode 100644
index 2fccb8c..0000000
--- a/frontend/src/config/navigation.js
+++ /dev/null
@@ -1,90 +0,0 @@
-/**
- * Navigation Configuration
- * Centralized navigation items for the application
- */
-import {
-  HomeIcon,
-  DocumentTextIcon as DocumentReportIcon,
-  CogIcon,
-  UserCircleIcon,
-  ChartBarIcon,
-  UsersIcon,
-  ClockIcon,
-  ArchiveBoxIcon,
-  BuildingOfficeIcon,
-} from "@heroicons/react/24/outline";
-
-export const navigation = [
-  // Primary Navigation
-  {
-    name: "Dashboard",
-    href: "/dashboard",
-    icon: HomeIcon,
-    gradient: "from-blue-500 to-cyan-500",
-    category: "main",
-  },
-  {
-    name: "Projects",
-    href: "/projects",
-    icon: UsersIcon,
-    gradient: "from-indigo-500 to-purple-500",
-    category: "main",
-  },
-  {
-    name: "Reports",
-    href: "/reports",
-    icon: DocumentReportIcon,
-    gradient: "from-purple-500 to-pink-500",
-    category: "main",
-  },
-  {
-    name: "Analytics",
-    href: "/analytics",
-    icon: ChartBarIcon,
-    gradient: "from-green-500 to-emerald-500",
-    category: "main",
-  },
-  // Enterprise Features
-  {
-    name: "User Management",
-    href: "/users",
-    icon: UserCircleIcon,
-    gradient: "from-teal-500 to-blue-500",
-    category: "enterprise",
-  },
-  {
-    name: "Audit Logs",
-    href: "/audit-logs",
-    icon: ClockIcon,
-    gradient: "from-amber-500 to-orange-500",
-    category: "enterprise",
-  },
-  {
-    name: "Data Retention",
-    href: "/retention-policies",
-    icon: ArchiveBoxIcon,
-    gradient: "from-rose-500 to-pink-500",
-    category: "enterprise",
-  },
-  {
-    name: "Compliance",
-    href: "/compliance",
-    icon: BuildingOfficeIcon,
-    gradient: "from-cyan-500 to-blue-500",
-    category: "enterprise",
-  },
-  // Settings
-  {
-    name: "Settings",
-    href: "/settings",
-    icon: CogIcon,
-    gradient: "from-gray-500 to-gray-600",
-    category: "settings",
-  },
-];
-
-export const getNavigationByCategory = (category) => {
-  return navigation.filter((item) => item.category === category);
-};
-
-export default navigation;
diff --git a/frontend/src/layouts/MainLayout.jsx b/frontend/src/layouts/MainLayout.jsx
index 86b9f47..0c9ffd9 100644
--- a/frontend/src/layouts/MainLayout.jsx
+++ b/frontend/src/layouts/MainLayout.jsx
@@ -28,6 +28,7 @@ const Analytics = lazy(() => import("../pages/Analytics"));
 const Reports = lazy(() => import("../pages/Reports"));
 const NotFound = lazy(() => import("../pages/NotFound"));
 const AdminDashboard = lazy(() => import("../pages/AdminDashboard"));
+const MLDashboard = lazy(() => import("../pages/MLDashboard"));
 const ProjectManagement = lazy(() => import("../components/projects/ProjectManagement"));
 const ProjectDetails = lazy(() => import("../components/projects/ProjectDetails"));
 const ReportDetails = lazy(() => import("../components/reports/ReportDetails"));
@@ -366,6 +367,16 @@ export const MainLayout = () => {
                     </ErrorBoundary>
                   }
                 />
+                <Route
+                  path="/admin/ml"
+                  element={
+                    <ErrorBoundary>
+                      <AdminRoute>
+                        <MLDashboard />
+                      </AdminRoute>
+                    </ErrorBoundary>
+                  }
+                />
                 <Route
                   path="/scheduled-scans"
                   element={
diff --git a/frontend/src/layouts/Sidebar.jsx b/frontend/src/layouts/Sidebar.jsx
index 047adc5..f2dbec6 100644
--- a/frontend/src/layouts/Sidebar.jsx
+++ b/frontend/src/layouts/Sidebar.jsx
@@ -21,6 +21,7 @@ import {
   ClipboardDocumentListIcon,
   ClockIcon,
   CpuChipIcon,
+  BeakerIcon,
   ClockIcon as ClockIconSidebar,
 } from "@heroicons/react/24/outline";
 import { OnyxLogo } from "../components/common";
@@ -100,6 +101,12 @@ const getNavigation = (user) => {
       icon: ClockIcon,
       gradient: "from-slate-500 to-gray-500",
     },
+    {
+      name: "ML Dashboard",
+      path: "/admin/ml",
+      icon: BeakerIcon,
+      gradient: "from-violet-500 to-purple-500",
+    },
   ];
 
   const settingsNavigation = [
@@ -125,11 +132,19 @@ const getNavigation = (user) => {
 /**
  * Navigation Item Component
  */
-const NavItem = ({ item, collapsed, onClick }) => {
+const NavItem = ({ item, collapsed, onClick, paths = [] }) => {
   const location = useLocation();
+  const hasMoreSpecificItem = paths.some(
+    (path) =>
+      path !== item.path &&
+      path.startsWith(item.path + "/") &&
+      (location.pathname === path || location.pathname.startsWith(path + "/"))
+  );
   const isActive =
     location.pathname === item.path ||
-    (item.path !== "/dashboard" && location.pathname.startsWith(item.path));
+    (item.path !== "/dashboard" &&
+      !hasMoreSpecificItem &&
+      location.pathname.startsWith(item.path + "/"));
   const Icon = item.icon;
 
   return (
@@ -138,7 +153,7 @@ const NavItem = ({ item, collapsed, onClick }) => {
       onClick={onClick}
       className="group relative block focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-900 rounded-xl min-h-[48px]"
       title={collapsed ? item.name : undefined}
-      aria-current={isActive ? "page" : undefined}
+      aria-current={isActive ? "page" : null}
     >
       {/* Active indicator with animated glow */}
       {isActive && (
@@ -222,6 +237,7 @@ const Logo = ({ collapsed }) => (
 const DesktopSidebar = ({ collapsed, onToggle }) => {
   const { user } = useAuth();
   const navigation = getNavigation(user);
+  const paths = navigation.map((item) => item.path);
 
   return (
     <aside
@@ -256,7 +272,8 @@ const DesktopSidebar = ({ collapsed, onToggle }) => {
               variants={{
                 hidden: { opacity: 0, x: -15 },
                 visible: { opacity: 1, x: 0 },
-              }}>
+              }}
+            >
               {item.separator && !collapsed && (
                 <div className="px-4 pt-4 pb-2">
                   <div className="border-t border-gray-700/50" />
@@ -270,7 +287,7 @@ const DesktopSidebar = ({ collapsed, onToggle }) => {
                   <div className="border-t border-gray-700/50" />
                 </div>
               )}
-              <NavItem item={item} collapsed={collapsed} />
+              <NavItem item={item} collapsed={collapsed} paths={paths} />
             </motion.div>
           ))}
         </motion.nav>
@@ -325,6 +342,7 @@ const MobileSidebar = ({ isOpen, onClose }) => {
 
   const { user } = useAuth();
   const navigation = getNavigation(user);
+  const paths = navigation.map((item) => item.path);
 
   return (
     <AnimatePresence>
@@ -398,7 +416,7 @@ const MobileSidebar = ({ isOpen, onClose }) => {
                         </span>
                       </div>
                     )}
-                    <NavItem item={item} collapsed={false} onClick={onClose} />
+                    <NavItem item={item} collapsed={false} onClick={onClose} paths={paths} />
                   </motion.div>
                 ))}
               </motion.nav>
diff --git a/frontend/src/layouts/Sidebar.test.jsx b/frontend/src/layouts/Sidebar.test.jsx
new file mode 100644
index 0000000..1d34ce4
--- /dev/null
+++ b/frontend/src/layouts/Sidebar.test.jsx
@@ -0,0 +1,51 @@
+import { describe, it, expect, vi, beforeEach } from "vitest";
+import { render, screen } from "@testing-library/react";
+import { MemoryRouter } from "react-router-dom";
+
+vi.mock("../components/auth", async (importOriginal) => ({
+  ...(await importOriginal()),
+  useAuth: vi.fn(),
+}));
+
+import { useAuth } from "../components/auth";
+import Sidebar from "./Sidebar";
+
+function renderSidebar(role, path = "/admin/ml") {
+  useAuth.mockReturnValue({ user: { role } });
+  return render(
+    <MemoryRouter initialEntries={[path]}>
+      <Sidebar collapsed={false} onToggle={vi.fn()} mobileOpen={false} onMobileClose={vi.fn()} />
+    </MemoryRouter>
+  );
+}
+
+beforeEach(() => {
+  vi.clearAllMocks();
+});
+
+describe("Sidebar administration navigation", () => {
+  it("shows the ML Dashboard link for admins", () => {
+    renderSidebar("admin");
+
+    expect(screen.getByText("ML Dashboard")).toBeInTheDocument();
+    expect(screen.getByText("ML Dashboard").closest("a")).toHaveAttribute("href", "/admin/ml");
+  });
+
+  it("hides the ML Dashboard link for non-admins", () => {
+    renderSidebar("analyst");
+
+    expect(screen.queryByText("ML Dashboard")).not.toBeInTheDocument();
+    expect(screen.queryByText("Admin Panel")).not.toBeInTheDocument();
+  });
+
+  it("highlights only the ML Dashboard on /admin/ml", () => {
+    renderSidebar("admin");
+
+    const active = screen
+      .getAllByRole("link")
+      .filter((el) => el.getAttribute("aria-current") === "page");
+
+    expect(active).toHaveLength(1);
+    expect(active[0]).toHaveTextContent("ML Dashboard");
+  });
+});
diff --git a/frontend/src/layouts/UIComponents.jsx b/frontend/src/layouts/UIComponents.jsx
index bc915e5..9227807 100644
--- a/frontend/src/layouts/UIComponents.jsx
+++ b/frontend/src/layouts/UIComponents.jsx
@@ -22,6 +22,7 @@ import {
   ArchiveBoxIcon,
   BuildingOfficeIcon,
   ChevronRightIcon,
+  BeakerIcon,
 } from "@heroicons/react/24/outline";
 
 // eslint-disable-next-line react-refresh/only-export-components
@@ -80,6 +81,12 @@ export const pageConfig = {
     icon: CogIcon,
     breadcrumb: ["Settings"],
   },
+  "/admin/ml": {
+    title: "ML Dashboard",
+    description: "Anomaly detection model status, training, and recent alerts",
+    icon: BeakerIcon,
+    breadcrumb: ["Admin", "ML Dashboard"],
+  },
 };
 
 // Breadcrumb Component
@@ -259,11 +266,7 @@ export const SkeletonCard = ({ className = "", lines = 3 }) => {
 // Loading State Component ΓÇö Branded skeleton shimmer
 export const LoadingState = ({ message = "Loading...", cards = 4 }) => {
   return (
-    <motion.div
-      initial={{ opacity: 0 }}
-      animate={{ opacity: 1 }}
-      transition={{ duration: 0.3 }}
-    >
+    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.3 }}>
       <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
         {Array.from({ length: cards }).map((_, i) => (
           <motion.div
diff --git a/frontend/src/pages/MLDashboard.jsx b/frontend/src/pages/MLDashboard.jsx
new file mode 100644
index 0000000..846eede
--- /dev/null
+++ b/frontend/src/pages/MLDashboard.jsx
@@ -0,0 +1,108 @@
+import { useQuery } from "@tanstack/react-query";
+import { motion } from "framer-motion";
+import { BeakerIcon, LockClosedIcon } from "@heroicons/react/24/outline";
+import { useAuth } from "../components/auth";
+import { mlAPI } from "../services/api";
+import { PageContainer, PageHeader, ErrorState, LoadingState } from "../layouts/UIComponents";
+import MLStatusPanel from "../components/admin/MLStatusPanel";
+import MLTrainPanel from "../components/admin/MLTrainPanel";
+import MLAnomaliesPanel from "../components/admin/MLAnomaliesPanel";
+
+const MLDashboard = () => {
+  const { user } = useAuth();
+  const isAdmin = user?.role === "admin" || user?.role === "ADMIN";
+
+  const statusQuery = useQuery({
+    queryKey: ["ml-status"],
+    queryFn: mlAPI.getStatus,
+    enabled: isAdmin,
+    refetchInterval: 30000,
+    staleTime: 30000,
+    retry: false,
+  });
+
+  const anomaliesQuery = useQuery({
+    queryKey: ["ml-anomalies"],
+    queryFn: mlAPI.getAnomalies,
+    enabled: isAdmin,
+    refetchInterval: 30000,
+    staleTime: 30000,
+    retry: false,
+  });
+
+  if (!isAdmin) {
+    return (
+      <motion.div
+        initial={{ opacity: 0, y: 20 }}
+        animate={{ opacity: 1, y: 0 }}
+        className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-900 to-black p-4 sm:p-6 lg:p-8"
+      >
+        <div className="max-w-2xl mx-auto mt-20">
+          <div className="bg-gray-900/50 backdrop-blur-sm border border-red-500/30 rounded-2xl p-8 text-center">
+            <div className="w-20 h-20 bg-red-500/20 rounded-2xl flex items-center justify-center mx-auto mb-6">
+              <LockClosedIcon className="w-10 h-10 text-red-400" />
+            </div>
+            <h2 className="text-2xl font-bold text-white mb-3">Admin Access Required</h2>
+            <p className="text-gray-400 mb-6">This area is restricted to administrators only.</p>
+            <p className="text-sm text-gray-500">
+              Your current role:{" "}
+              <span className="text-cyan-400 font-medium">{user?.role || "Unknown"}</span>
+            </p>
+          </div>
+        </div>
+      </motion.div>
+    );
+  }
+
+  return (
+    <PageContainer>
+      <div className="max-w-7xl mx-auto relative z-10">
+        <PageHeader
+          title="ML Dashboard"
+          description="Anomaly detection model status, training, and recent alerts"
+          icon={BeakerIcon}
+          breadcrumb={["Admin", "ML Dashboard"]}
+        />
+
+        <div className="bg-gray-900/50 backdrop-blur-sm border border-gray-800/50 rounded-2xl p-6 mb-6">
+          <h2 className="text-lg font-semibold text-white mb-4">Model Status &amp; Training</h2>
+          {statusQuery.isLoading ? (
+            <LoadingState message="Loading ML status..." cards={3} />
+          ) : statusQuery.isError ? (
+            <ErrorState
+              title="Failed to load ML status"
+              message={statusQuery.error?.response?.data?.detail || statusQuery.error?.message}
+              onRetry={() => statusQuery.refetch()}
+            />
+          ) : (
+            <div className="space-y-6">
+              <MLStatusPanel status={statusQuery.data} />
+              <div className="border-t border-gray-800/50 pt-4">
+                <MLTrainPanel status={statusQuery.data} />
+              </div>
+            </div>
+          )}
+        </div>
+
+        <div className="bg-gray-900/50 backdrop-blur-sm border border-gray-800/50 rounded-2xl p-6">
+          <h2 className="text-lg font-semibold text-white mb-4">Recent Anomalies</h2>
+          {anomaliesQuery.isLoading ? (
+            <LoadingState message="Loading anomaly data..." cards={2} />
+          ) : anomaliesQuery.isError ? (
+            <ErrorState
+              title="Failed to load anomaly data"
+              message={
+                anomaliesQuery.error?.response?.data?.detail || anomaliesQuery.error?.message
+              }
+              onRetry={() => anomaliesQuery.refetch()}
+            />
+          ) : (
+            <MLAnomaliesPanel data={anomaliesQuery.data} />
+          )}
+        </div>
+      </div>
+    </PageContainer>
+  );
+};
+
+export default MLDashboard;
diff --git a/frontend/src/pages/MLDashboard.test.jsx b/frontend/src/pages/MLDashboard.test.jsx
new file mode 100644
index 0000000..c41349b
--- /dev/null
+++ b/frontend/src/pages/MLDashboard.test.jsx
@@ -0,0 +1,143 @@
+import { describe, it, expect, vi, beforeEach } from "vitest";
+import { render, screen } from "@testing-library/react";
+import userEvent from "@testing-library/user-event";
+import { MemoryRouter } from "react-router-dom";
+import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
+
+vi.mock("../services/api", () => ({
+  mlAPI: { train: vi.fn(), getStatus: vi.fn(), getAnomalies: vi.fn() },
+}));
+vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
+vi.mock("../components/auth", async (importOriginal) => ({
+  ...(await importOriginal()),
+  useAuth: vi.fn(),
+}));
+
+import { mlAPI } from "../services/api";
+import { useAuth } from "../components/auth";
+import MLDashboard from "./MLDashboard";
+
+const STATUS = {
+  isolation_forest_enabled: true,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: true,
+  sklearn_available: true,
+  active_model: {
+    model_id: "iso-forest-abc123",
+    training_data_size: 120,
+    anomaly_rate: 0.0833,
+    last_trained: "2026-10-18T12:00:00Z",
+  },
+};
+
+const ANOMALIES = {
+  recent_alerts: [
+    {
+      alert_id: "a1",
+      anomaly_type: "severity_spike",
+      severity: "HIGH",
+      description: "Spike detected",
+      timestamp: "2026-10-17 10:30:00",
+    },
+  ],
+  alert_statistics: { HIGH: 1 },
+  active_model: null,
+  total_recent_alerts: 1,
+  anomaly_detection_status: "active",
+};
+
+function renderPage() {
+  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
+  return render(
+    <MemoryRouter initialEntries={["/admin/ml"]}>
+      <QueryClientProvider client={client}>
+        <MLDashboard />
+      </QueryClientProvider>
+    </MemoryRouter>
+  );
+}
+
+beforeEach(() => {
+  vi.clearAllMocks();
+  useAuth.mockReturnValue({ user: { role: "admin" } });
+  mlAPI.getStatus.mockResolvedValue(STATUS);
+  mlAPI.getAnomalies.mockResolvedValue(ANOMALIES);
+});
+
+describe("MLDashboard", () => {
+  it("blocks non-admins without calling the API", () => {
+    useAuth.mockReturnValue({ user: { role: "analyst" } });
+
+    renderPage();
+
+    expect(screen.getByText("Admin Access Required")).toBeInTheDocument();
+    expect(mlAPI.getStatus).not.toHaveBeenCalled();
+    expect(mlAPI.getAnomalies).not.toHaveBeenCalled();
+  });
+
+  it("shows loading states while fetching", () => {
+    mlAPI.getStatus.mockReturnValue(new Promise(() => {}));
+    mlAPI.getAnomalies.mockReturnValue(new Promise(() => {}));
+
+    renderPage();
+
+    expect(screen.getByText("Loading ML status...")).toBeInTheDocument();
+    expect(screen.getByText("Loading anomaly data...")).toBeInTheDocument();
+  });
+
+  it("renders status, training, and anomaly data for admins", async () => {
+    renderPage();
+
+    expect(await screen.findByText("Enabled")).toBeInTheDocument();
+    expect(screen.getByText("Trained")).toBeInTheDocument();
+    expect(screen.getByText("iso-forest-abc123")).toBeInTheDocument();
+    expect(screen.getByRole("button", { name: /train model/i })).toBeEnabled();
+    expect(screen.getByText("severity_spike")).toBeInTheDocument();
+    expect(screen.getByText("1 alerts in the last 7 days")).toBeInTheDocument();
+  });
+
+  it("surfaces a status failure with retry that recovers", async () => {
+    mlAPI.getStatus.mockRejectedValueOnce({
+      response: { status: 500, data: { detail: "boom" } },
+    });
+    const user = userEvent.setup();
+
+    renderPage();
+
+    expect(await screen.findByText("Failed to load ML status")).toBeInTheDocument();
+    expect(screen.getByText("boom")).toBeInTheDocument();
+
+    await user.click(screen.getByRole("button", { name: /try again/i }));
+
+    expect(await screen.findByText("Enabled")).toBeInTheDocument();
+    expect(mlAPI.getStatus).toHaveBeenCalledTimes(2);
+  });
+
+  it("isolates anomaly failures from the status panel", async () => {
+    mlAPI.getAnomalies.mockRejectedValueOnce({
+      response: { status: 403, data: { detail: "Admin access required" } },
+    });
+
+    renderPage();
+
+    expect(await screen.findByText("Failed to load anomaly data")).toBeInTheDocument();
+    expect(screen.getByText("Enabled")).toBeInTheDocument();
+  });
+
+  it("renders the degraded anomaly state", async () => {
+    mlAPI.getAnomalies.mockResolvedValue({
+      recent_alerts: [],
+      alert_statistics: {},
+      active_model: null,
+      total_recent_alerts: 0,
+      anomaly_detection_status: "degraded",
+      error: "no such table: anomaly_alerts",
+    });
+
+    renderPage();
+
+    expect(await screen.findByText("Anomaly detection unavailable")).toBeInTheDocument();
+    expect(screen.getByText("no such table: anomaly_alerts")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/services/api.js b/frontend/src/services/api.js
index 94918f7..fd4ac7d 100644
--- a/frontend/src/services/api.js
+++ b/frontend/src/services/api.js
@@ -2125,5 +2125,41 @@ export const secretHistoryAPI = {
   },
 };
 
+/**
+ * ML API
+ * Admin-only anomaly detection model endpoints
+ */
+export const mlAPI = {
+  getStatus: async () => {
+    try {
+      const response = await api.get("/ml/status");
+      return response.data;
+    } catch (error) {
+      console.error("Error fetching ML status:", error);
+      throw error;
+    }
+  },
+
+  train: async () => {
+    try {
+      const response = await api.post("/ml/train", null, { timeout: 300000 });
+      return response.data;
+    } catch (error) {
+      console.error("Error training ML model:", error);
+      throw error;
+    }
+  },
+
+  getAnomalies: async () => {
+    try {
+      const response = await api.get("/ml/anomalies");
+      return response.data;
+    } catch (error) {
+      console.error("Error fetching ML anomalies:", error);
+      throw error;
+    }
+  },
+};
+
 // Default export
 export default api;
diff --git a/frontend/src/services/mlAPI.test.js b/frontend/src/services/mlAPI.test.js
new file mode 100644
index 0000000..d18b2c2
--- /dev/null
+++ b/frontend/src/services/mlAPI.test.js
@@ -0,0 +1,50 @@
+import { describe, it, expect, vi, beforeEach } from "vitest";
+import { mlAPI, api } from "./api";
+
+describe("mlAPI", () => {
+  beforeEach(() => {
+    vi.restoreAllMocks();
+  });
+
+  it("fetches the ML status", async () => {
+    const getSpy = vi.spyOn(api, "get").mockResolvedValue({
+      data: { model_trained: false, isolation_forest_enabled: false },
+    });
+
+    const result = await mlAPI.getStatus();
+
+    expect(getSpy).toHaveBeenCalledWith("/ml/status");
+    expect(result).toEqual({ model_trained: false, isolation_forest_enabled: false });
+  });
+
+  it("trains with a long per-request timeout and propagates errors", async () => {
+    const postSpy = vi.spyOn(api, "post").mockResolvedValue({
+      data: { model_id: "m1", training_data_size: 42 },
+    });
+
+    const result = await mlAPI.train();
+
+    expect(postSpy).toHaveBeenCalledWith("/ml/train", null, { timeout: 300000 });
+    expect(result).toEqual({ model_id: "m1", training_data_size: 42 });
+
+    postSpy.mockRejectedValue(new Error("boom"));
+    await expect(mlAPI.train()).rejects.toThrow("boom");
+  });
+
+  it("fetches the anomaly dashboard", async () => {
+    const getSpy = vi.spyOn(api, "get").mockResolvedValue({
+      data: { recent_alerts: [], anomaly_detection_status: "training_required" },
+    });
+
+    const result = await mlAPI.getAnomalies();
+
+    expect(getSpy).toHaveBeenCalledWith("/ml/anomalies");
+    expect(result).toEqual({ recent_alerts: [], anomaly_detection_status: "training_required" });
+  });
+
+  it("propagates status errors", async () => {
+    vi.spyOn(api, "get").mockRejectedValue(new Error("network"));
+
+    await expect(mlAPI.getStatus()).rejects.toThrow("network");
+  });
+});
diff --git a/frontend/src/stories/MLAnomaliesPanel.stories.jsx b/frontend/src/stories/MLAnomaliesPanel.stories.jsx
new file mode 100644
index 0000000..7916879
--- /dev/null
+++ b/frontend/src/stories/MLAnomaliesPanel.stories.jsx
@@ -0,0 +1,77 @@
+import MLAnomaliesPanel from "../components/admin/MLAnomaliesPanel";
+
+const ACTIVE_DATA = {
+  recent_alerts: [
+    {
+      alert_id: "a1",
+      anomaly_type: "severity_spike",
+      severity: "CRITICAL",
+      description: "Critical findings spiked 3x above the training baseline",
+      timestamp: "2026-10-17 10:30:00",
+    },
+    {
+      alert_id: "a2",
+      anomaly_type: "frequency_anomaly",
+      severity: "HIGH",
+      description: "Scan frequency doubled within the trailing window",
+      timestamp: "2026-10-16 09:00:00",
+    },
+  ],
+  alert_statistics: { CRITICAL: 2, HIGH: 1 },
+  active_model: {
+    model_id: "iso-forest-4f2a91",
+    model_type: "isolation_forest",
+    training_data_size: 120,
+    last_trained: "2026-10-18 08:00:00",
+    anomaly_rate: 0.0833,
+    score_mean: -0.0412,
+    score_std: 0.0119,
+  },
+  total_recent_alerts: 3,
+  anomaly_detection_status: "active",
+};
+
+export default {
+  title: "Admin/MLAnomaliesPanel",
+  component: MLAnomaliesPanel,
+  decorators: [
+    (Story) => (
+      <div className="bg-gray-900 p-6">
+        <Story />
+      </div>
+    ),
+  ],
+};
+
+export const Active = {
+  args: { data: ACTIVE_DATA },
+};
+
+export const EmptyActive = {
+  args: { data: { ...ACTIVE_DATA, recent_alerts: [], total_recent_alerts: 0 } },
+};
+
+export const TrainingRequired = {
+  args: {
+    data: {
+      recent_alerts: [],
+      alert_statistics: {},
+      active_model: null,
+      total_recent_alerts: 0,
+      anomaly_detection_status: "training_required",
+    },
+  },
+};
+
+export const Degraded = {
+  args: {
+    data: {
+      recent_alerts: [],
+      alert_statistics: {},
+      active_model: null,
+      total_recent_alerts: 0,
+      anomaly_detection_status: "degraded",
+      error: "no such table: anomaly_alerts",
+    },
+  },
+};
diff --git a/frontend/src/stories/MLStatusPanel.stories.jsx b/frontend/src/stories/MLStatusPanel.stories.jsx
new file mode 100644
index 0000000..686922c
--- /dev/null
+++ b/frontend/src/stories/MLStatusPanel.stories.jsx
@@ -0,0 +1,54 @@
+import MLStatusPanel from "../components/admin/MLStatusPanel";
+
+const DISABLED_STATUS = {
+  isolation_forest_enabled: false,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: false,
+  sklearn_available: false,
+  active_model: null,
+};
+
+const READY_STATUS = {
+  isolation_forest_enabled: true,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: false,
+  sklearn_available: true,
+  active_model: null,
+};
+
+const TRAINED_STATUS = {
+  ...READY_STATUS,
+  model_trained: true,
+  active_model: {
+    model_id: "iso-forest-4f2a91",
+    training_data_size: 120,
+    anomaly_rate: 0.0833,
+    last_trained: "2026-10-18T12:00:00Z",
+  },
+};
+
+export default {
+  title: "Admin/MLStatusPanel",
+  component: MLStatusPanel,
+  decorators: [
+    (Story) => (
+      <div className="bg-gray-900 p-6">
+        <Story />
+      </div>
+    ),
+  ],
+};
+
+export const Disabled = {
+  args: { status: DISABLED_STATUS },
+};
+
+export const Ready = {
+  args: { status: READY_STATUS },
+};
+
+export const Trained = {
+  args: { status: TRAINED_STATUS },
+};
diff --git a/frontend/src/stories/MLTrainPanel.stories.jsx b/frontend/src/stories/MLTrainPanel.stories.jsx
new file mode 100644
index 0000000..d5c4f5e
--- /dev/null
+++ b/frontend/src/stories/MLTrainPanel.stories.jsx
@@ -0,0 +1,46 @@
+import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
+import MLTrainPanel from "../components/admin/MLTrainPanel";
+
+const queryClient = new QueryClient({
+  defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
+});
+
+const DISABLED_STATUS = {
+  isolation_forest_enabled: false,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: false,
+  sklearn_available: false,
+  active_model: null,
+};
+
+const READY_STATUS = {
+  isolation_forest_enabled: true,
+  min_training_scans: 30,
+  training_window_days: 90,
+  model_trained: false,
+  sklearn_available: true,
+  active_model: null,
+};
+
+export default {
+  title: "Admin/MLTrainPanel",
+  component: MLTrainPanel,
+  decorators: [
+    (Story) => (
+      <QueryClientProvider client={queryClient}>
+        <div className="bg-gray-900 p-6">
+          <Story />
+        </div>
+      </QueryClientProvider>
+    ),
+  ],
+};
+
+export const GatedDisabled = {
+  args: { status: DISABLED_STATUS },
+};
+
+export const Ready = {
+  args: { status: READY_STATUS },
+};
