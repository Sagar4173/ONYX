import { motion } from "framer-motion";
import { useState, useEffect, useCallback, useRef } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ShieldCheckIcon,
  PlayIcon,
  StopIcon,
  ArrowPathIcon,
  ExclamationCircleIcon,
  ClockIcon,
  Cog6ToothIcon,
} from "@heroicons/react/24/outline";
import toast from "@/lib/toast";
import { projectsAPI, reportsAPI, websocketService } from "../../services/api";
import { normalizeProjectScannersForMode } from "../../utils/scanTypes";
import { useOnboarding } from "../../hooks/useOnboarding";
import { PageContainer, PageHeader } from "../../layouts";
import ProjectOnboardingCallout from "../onboarding/ProjectOnboardingCallout";
import ProjectSidebar from "./ProjectSidebar";
import ParticleBackground from "./ParticleBackground";
import ScanPipeline from "./ScanPipeline";
import LiveConsole from "./LiveConsole";
import MetricsDashboard from "./MetricsDashboard";
import OverviewTab from "./OverviewTab";
import ScanHistoryTab from "./ScanHistoryTab";
import SettingsTab from "./SettingsTab";
import DeleteProjectModal from "./DeleteProjectModal";

const TABS = [
  { key: "overview", label: "Overview", icon: ShieldCheckIcon },
  { key: "scans", label: "Scan History", icon: ClockIcon },
  { key: "settings", label: "Settings", icon: Cog6ToothIcon },
];

const TERMINAL_SCAN_STATUSES = new Set(["completed", "partial", "failed", "cancelled"]);

const clampPercentage = (value, fallback = 0) => {
  const numeric = Number(value);
  if (Number.isFinite(numeric)) {
    return Math.max(0, Math.min(100, Math.round(numeric)));
  }
  const fallbackNumeric = Number(fallback);
  if (Number.isFinite(fallbackNumeric)) {
    return Math.max(0, Math.min(100, Math.round(fallbackNumeric)));
  }
  return 0;
};

const normalizeScanStatus = (status, payload = {}) => {
  const raw = typeof status === "string" ? status.toLowerCase() : "pending";
  if (payload?.is_cancelled) return "cancelled";
  if (raw === "failed" && payload?.error_message === "Scan cancelled by user") {
    return "cancelled";
  }
  if (raw === "started" || raw === "in_progress") return "running";
  return raw;
};

const ProjectDetails = () => {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedTab = searchParams.get("tab");
  const activeTab = TABS.some((tab) => tab.key === requestedTab) ? requestedTab : "overview";
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  const [activeScan, setActiveScan] = useState(null);
  const [scanProgress, setScanProgress] = useState(0);
  const [isPolling, setIsPolling] = useState(false);
  const [scanCompleted, setScanCompleted] = useState(false);
  const [scanLog, setScanLog] = useState([]);
  const [connectionState, setConnectionState] = useState(
    () => websocketService.getStatus?.() || "disconnected"
  );
  const hasShownCompletionToast = useRef(false);
  const activeScanRef = useRef(null);
  const invalidationTimerRef = useRef(null);
  const { status: onboardingStatus } = useOnboarding();

  const {
    data: project,
    isLoading: projectLoading,
    error: projectError,
    refetch: refetchProject,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsAPI.getProject(projectId),
    enabled: !!projectId,
  });

  const {
    data: scanHistory,
    isLoading: scanHistoryLoading,
    refetch: refetchScanHistory,
  } = useQuery({
    queryKey: ["projectScans", projectId],
    queryFn: () => reportsAPI.getReports({ project_id: projectId, limit: 20 }),
    enabled: !!projectId,
    refetchInterval: isPolling ? 3000 : false,
    staleTime: 0,
    refetchOnMount: "always",
  });

  // When returning to a project while a scan is still running, reattach the
  // live console/polling loop instead of stranding it in the history list.
  useEffect(() => {
    if (activeScanRef.current || isPolling) return;
    const reports = scanHistory?.reports || [];
    const active = reports.find((report) =>
      ["running", "pending", "in_progress"].includes(report.status)
    );
    if (!active?.scan_id) return;
    const progress = clampPercentage(active.progress, 0);
    const reattachedScan = {
      scan_id: active.scan_id,
      status: normalizeScanStatus(active.status, active),
      project_name: active.project_name || project?.name,
      started_at: active.created_at,
      current_scanner: active.current_scanner || "Reattaching to active scan...",
      progress,
      scan_types: active.scan_types,
    };
    activeScanRef.current = reattachedScan;
    setActiveScan(reattachedScan);
    setScanProgress((prev) => Math.max(clampPercentage(prev, 0), progress));
    setIsPolling(true);
  }, [scanHistory, isPolling, project?.name]);

  const { data: projectAnalytics, refetch: refetchAnalytics } = useQuery({
    queryKey: ["projectAnalytics", projectId],
    queryFn: () => projectsAPI.getProjectAnalytics(projectId),
    enabled: !!projectId,
  });

  useEffect(() => {
    const handler = () => setShowDeleteModal(true);
    document.addEventListener("open-delete-modal", handler);
    return () => document.removeEventListener("open-delete-modal", handler);
  }, []);

  useEffect(
    () => () => {
      if (invalidationTimerRef.current) clearTimeout(invalidationTimerRef.current);
    },
    []
  );

  const applyScanUpdate = useCallback(
    (update, { expectedScanId } = {}) => {
      if (!update || typeof update !== "object") return;
      const current = activeScanRef.current;
      if (!current) return;
      if (expectedScanId && current.scan_id !== expectedScanId) return;
      if (update.scan_id && update.scan_id !== current.scan_id) return;
      if (TERMINAL_SCAN_STATUSES.has(current.status)) return;

      const nextStatus = normalizeScanStatus(update.status || current.status, update);
      const nextTerminal = TERMINAL_SCAN_STATUSES.has(nextStatus);
      const incomingProgress = update.progress ?? update.scan_state?.progress;
      let nextProgress = clampPercentage(current.progress, 0);
      if (nextStatus === "completed" || nextStatus === "partial") {
        nextProgress = 100;
      } else {
        if (incomingProgress !== undefined && incomingProgress !== null) {
          nextProgress = Math.max(nextProgress, clampPercentage(incomingProgress, nextProgress));
        }
        if (update.scan_state?.progress !== undefined && update.scan_state?.progress !== null) {
          nextProgress = Math.max(
            nextProgress,
            clampPercentage(update.scan_state.progress, nextProgress)
          );
        }
      }

      const nextScan = {
        ...current,
        status: nextStatus,
        progress: nextProgress,
        current_scanner: nextTerminal ? null : (update.current_scanner ?? current.current_scanner),
        scan_state: update.scan_state ?? current.scan_state,
        total_findings: update.total_findings ?? current.total_findings,
        findings_by_severity: update.findings_by_severity ?? current.findings_by_severity,
        scan_types: update.scan_types ?? current.scan_types,
        tools_used: update.tools_used ?? current.tools_used,
        failed_tools: update.failed_tools ?? current.failed_tools,
        failed_stages: update.failed_stages ?? current.failed_stages,
        stage_coverage: update.stage_coverage ?? current.stage_coverage,
        error_message: update.error_message ?? update.error ?? current.error_message ?? null,
        message: update.message ?? current.message,
        started_at: current.started_at,
        report_id: update.id || current.report_id || current.scan_id,
        completed_at: nextTerminal
          ? update.completed_at || new Date().toISOString()
          : current.completed_at,
      };

      activeScanRef.current = nextScan;
      setActiveScan(nextScan);
      setScanProgress((prev) => Math.max(clampPercentage(prev, 0), nextProgress));
      if (Array.isArray(update.log) && update.log.length > 0) {
        setScanLog(update.log);
      }

      if (nextTerminal) {
        setIsPolling(false);
        setScanCompleted(true);
        if (!hasShownCompletionToast.current) {
          hasShownCompletionToast.current = true;
          if (nextStatus === "completed") {
            const criticalHigh =
              (nextScan.findings_by_severity?.critical || 0) +
              (nextScan.findings_by_severity?.high || 0);
            const totalFindings = nextScan.total_findings || 0;
            if (criticalHigh > 0)
              toast.error(
                `Scan completed with ${criticalHigh} critical/high severity issues! Total: ${totalFindings} findings.`,
                { duration: 5000 }
              );
            else if (totalFindings > 0)
              toast.success(
                `Scan completed! Found ${totalFindings} findings (no critical/high issues).`,
                { duration: 4000 }
              );
            else
              toast.success("Scan completed! No security issues found.", {
                duration: 4000,
              });
          } else if (nextStatus === "partial") {
            toast("Scan finished partially: some scanners failed, so findings may be incomplete.", {
              icon: "info",
              duration: 5000,
            });
          } else if (nextStatus === "cancelled") {
            toast("Scan was cancelled.", { icon: "info" });
          } else {
            toast.error(nextScan.error_message || "Scan failed.");
          }
        }
        if (invalidationTimerRef.current) {
          clearTimeout(invalidationTimerRef.current);
        }
        invalidationTimerRef.current = setTimeout(() => {
          queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
          queryClient.invalidateQueries({ queryKey: ["project", projectId] });
          queryClient.invalidateQueries({
            queryKey: ["projectAnalytics", projectId],
          });
          queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
          queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
          queryClient.invalidateQueries({ queryKey: ["onboarding"] });
          refetchProject();
          refetchScanHistory();
          refetchAnalytics();
        }, 1000);
      }
    },
    [projectId, queryClient, refetchAnalytics, refetchProject, refetchScanHistory]
  );

  const pollScanStatus = useCallback(
    async (scanId) => {
      if (!scanId) return;
      try {
        const status = await reportsAPI.getScanStatus(scanId);
        if (status) {
          applyScanUpdate(status, { expectedScanId: scanId });
        }
      } catch (error) {
        if (activeScanRef.current?.scan_id === scanId) {
          console.error("Error polling scan status:", error);
        }
      }
    },
    [applyScanUpdate]
  );

  useEffect(() => {
    const scanId = activeScan?.scan_id;
    if (!isPolling || !scanId) return undefined;
    pollScanStatus(scanId);
    const interval = setInterval(() => pollScanStatus(scanId), 2000);
    return () => clearInterval(interval);
  }, [isPolling, activeScan?.scan_id, pollScanStatus]);

  // Merge real-time scan updates for this project's scan with polling. Both
  // paths funnel through applyScanUpdate so progress stays monotonic.
  useEffect(() => {
    const handleScanUpdate = (payload) => {
      const update = payload?.data || payload;
      if (!update || typeof update !== "object") return;
      const current = activeScanRef.current;
      if (!current || !update.scan_id || update.scan_id !== current.scan_id) {
        return;
      }
      applyScanUpdate(update, { expectedScanId: current.scan_id });
    };
    const handleConnected = () => setConnectionState("connected");
    const handleDisconnected = () => setConnectionState("disconnected");

    websocketService.on("scan_update", handleScanUpdate);
    websocketService.on("connected", handleConnected);
    websocketService.on("disconnected", handleDisconnected);
    setConnectionState(websocketService.getStatus?.() || "disconnected");
    return () => {
      websocketService.off("scan_update", handleScanUpdate);
      websocketService.off("connected", handleConnected);
      websocketService.off("disconnected", handleDisconnected);
    };
  }, [applyScanUpdate]);

  const startScanMutation = useMutation({
    mutationFn: (scanData) => reportsAPI.startScan(scanData),
    onSuccess: (data) => {
      toast.success("Security scan started! Monitoring progress...");
      if (invalidationTimerRef.current) {
        clearTimeout(invalidationTimerRef.current);
        invalidationTimerRef.current = null;
      }
      hasShownCompletionToast.current = false;
      setScanCompleted(false);
      setScanLog([]);
      const nextScan = {
        scan_id: data.scan_id,
        status: normalizeScanStatus(data.status || "pending"),
        project_name: data.project_name,
        started_at: new Date().toISOString(),
        current_scanner: "Initializing...",
        progress: 0,
        scan_types: data.scan_types,
      };
      activeScanRef.current = nextScan;
      setActiveScan(nextScan);
      setScanProgress(0);
      setIsPolling(true);
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
    },
    onError: (error) => toast.error(error.message || "Failed to start scan"),
  });

  const stopScanMutation = useMutation({
    mutationFn: (scanId) => reportsAPI.stopScan(scanId),
    onSuccess: (data, scanId) => {
      const current = activeScanRef.current;
      const targetScanId = data?.scan_id || scanId;
      const cancelledProgress = Math.max(
        clampPercentage(current?.progress, 0),
        clampPercentage(data?.progress, current?.progress ?? 0)
      );
      const previousState = current?.scan_state;
      const fallbackScanners = Array.isArray(previousState?.scanners)
        ? previousState.scanners.map((scanner) =>
            scanner?.state === "pending" || scanner?.state === "running"
              ? {
                  ...scanner,
                  state: "skipped",
                  message: "Cancelled before completion",
                }
              : scanner
          )
        : [];
      const cancelledState = data?.scan_state || {
        ...(previousState && typeof previousState === "object" ? previousState : {}),
        version: 1,
        phase: "cancelled",
        progress: cancelledProgress,
        message: data?.error_message || "Scan cancelled by user",
        current_scanner: null,
        scanners: fallbackScanners,
      };

      if (
        current &&
        current.scan_id === targetScanId &&
        !TERMINAL_SCAN_STATUSES.has(current.status)
      ) {
        const nextScan = {
          ...current,
          status: "cancelled",
          progress: cancelledProgress,
          current_scanner: null,
          scan_state: cancelledState,
          error_message: data?.error_message || current.error_message || "Scan cancelled by user",
          completed_at: data?.completed_at || new Date().toISOString(),
        };
        activeScanRef.current = nextScan;
        setActiveScan(nextScan);
        setScanProgress((prev) => Math.max(clampPercentage(prev, 0), cancelledProgress));
      }
      setScanCompleted(true);
      setIsPolling(false);
      hasShownCompletionToast.current = true;
      toast("Scan cancelled.", { icon: "info" });
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
    },
    onError: (error) => toast.error(error.message || "Failed to stop scan"),
  });

  const deleteProjectMutation = useMutation({
    mutationFn: () => projectsAPI.deleteProject(projectId),
    onSuccess: () => {
      toast.success("Project deleted successfully!");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["userProjects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
      navigate("/projects");
    },
    onError: (error) => toast.error(error.message || "Failed to delete project"),
  });

  const handleStartScan = () => {
    const current = activeScanRef.current;
    const hasActiveScan = current && !TERMINAL_SCAN_STATUSES.has(current.status);
    if (!project || hasActiveScan) return;
    const scanMode = project.scan_config?.scan_mode || (project.repository ? "repository" : "live");
    const payload = {
      scan_mode: scanMode,
      scan_types: normalizeProjectScannersForMode(project.scan_config?.enabled_scanners, scanMode),
      project_id: projectId,
    };
    if (scanMode !== "live") {
      payload.repository_url = project.repository?.url;
      payload.branch = project.repository?.branch || "main";
    }
    if (scanMode !== "repository") {
      payload.dast_target_url = project.scan_config?.dast_target_url || undefined;
      payload.dast_authorized = Boolean(project.scan_config?.dast_authorized);
      payload.host_audit_enabled =
        scanMode === "full_assessment" && Boolean(project.scan_config?.host_audit_enabled);
    }
    startScanMutation.mutate(payload);
  };

  const handleStopScan = () => {
    const current = activeScanRef.current;
    if (current?.scan_id && !TERMINAL_SCAN_STATUSES.has(current.status)) {
      stopScanMutation.mutate(current.scan_id);
    }
  };

  const handleDeleteProject = () => {
    if (deleteConfirmText !== "DELETE") return;
    deleteProjectMutation.mutate();
    setShowDeleteModal(false);
    setDeleteConfirmText("");
  };

  const handleTabChange = (tabKey) => {
    const next = new URLSearchParams(searchParams);
    if (tabKey === "overview") next.delete("tab");
    else next.set("tab", tabKey);
    setSearchParams(next, { replace: true });
  };

  if (projectLoading) {
    return (
      <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
        <div className="flex min-h-[60vh] items-center justify-center">
          <div className="text-center">
            <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Loading project details
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (projectError || !project) {
    return (
      <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
        <div className="flex min-h-[60vh] items-center justify-center">
          <div className="max-w-md text-center">
            <div className="mx-auto mb-4 inline-flex rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4">
              <ExclamationCircleIcon className="h-10 w-10 text-red-300" />
            </div>
            <h2 className="mb-2 font-display text-2xl text-white">Project Not Found</h2>
            <p className="mb-6 text-sm text-gray-500">
              The project you're looking for doesn't exist or you don't have access to it.
            </p>
            <button
              onClick={() => navigate("/projects")}
              className="rounded-onyx bg-brass-400 px-6 py-3 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
            >
              Back to Projects
            </button>
          </div>
        </div>
      </div>
    );
  }

  const rawStats = project.stats || {};
  const analyticsStats =
    projectAnalytics?.basic_stats && typeof projectAnalytics.basic_stats === "object"
      ? projectAnalytics.basic_stats
      : {};
  const stats = { ...rawStats };
  for (const key of [
    "total_scans",
    "last_scan_date",
    "security_score",
    "compliance_score",
    "sast_coverage",
    "secrets_coverage",
    "deps_coverage",
    "container_coverage",
    "iac_coverage",
    "dast_coverage",
  ]) {
    if (
      (stats[key] === undefined || stats[key] === null || stats[key] === 0) &&
      analyticsStats[key] !== undefined &&
      analyticsStats[key] !== null
    ) {
      stats[key] = analyticsStats[key];
    }
  }
  const liveFindings =
    scanCompleted && activeScan?.findings_by_severity ? activeScan.findings_by_severity : null;
  const vulnCounts = {
    critical: liveFindings?.critical ?? stats.critical_vulnerabilities ?? 0,
    high: liveFindings?.high ?? stats.high_vulnerabilities ?? 0,
    medium: liveFindings?.medium ?? stats.medium_vulnerabilities ?? 0,
    low: liveFindings?.low ?? stats.low_vulnerabilities ?? 0,
  };
  const totalVulns = vulnCounts.critical + vulnCounts.high + vulnCounts.medium + vulnCounts.low;
  const liveSecurityScore = liveFindings
    ? Math.max(
        0,
        100 -
          (vulnCounts.critical * 25 +
            vulnCounts.high * 15 +
            vulnCounts.medium * 5 +
            vulnCounts.low * 1)
      )
    : null;
  const hasScanData = (stats.total_scans || 0) > 0 || liveSecurityScore !== null;
  const securityScore = liveSecurityScore ?? (hasScanData ? stats.security_score : null);

  const runningScans =
    scanHistory?.reports?.filter(
      (r) =>
        ["running", "pending", "in_progress"].includes(r.status) &&
        r.scan_id !== activeScan?.scan_id
    ) || [];
  const isScanActive =
    !scanCompleted &&
    ((activeScan &&
      !TERMINAL_SCAN_STATUSES.has(normalizeScanStatus(activeScan.status, activeScan))) ||
      runningScans.length > 0);
  const showScanWorkspace = Boolean(
    activeScan || isScanActive || scanCompleted || scanLog.length > 0
  );

  const liveScanData = {
    activeScan,
    scanProgress,
    scanCompleted,
    isScanActive,
    connectionState,
    isStopping: stopScanMutation.isPending,
    isStarting: startScanMutation.isPending,
    onStopScan: handleStopScan,
    onStartScan: handleStartScan,
    scanLog,
    onDismiss: () => {
      activeScanRef.current = null;
      setActiveScan(null);
      setScanCompleted(false);
      setScanProgress(0);
      setScanLog([]);
    },
    onRunNewScan: () => {
      activeScanRef.current = null;
      setActiveScan(null);
      setScanCompleted(false);
      setScanProgress(0);
      setScanLog([]);
      hasShownCompletionToast.current = false;
      handleStartScan();
    },
  };

  return (
    <div className="relative min-h-screen bg-[#0b0c0d]">
      <ParticleBackground />
      <PageContainer>
        <div className="relative z-10 mx-auto max-w-7xl">
          <PageHeader
            title={project.name}
            description={project.description || "No description provided"}
            icon={ShieldCheckIcon}
            breadcrumb={["Projects", project.name]}
            actions={
              <div className="flex items-center gap-3">
                {isScanActive ? (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleStopScan}
                      disabled={stopScanMutation.isPending}
                      className="flex items-center gap-2 rounded-onyx border border-red-500/30 bg-red-500/10 px-5 py-2.5 text-sm font-medium text-red-300 transition-colors hover:bg-red-500/15 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                    >
                      <StopIcon className="h-4 w-4" />
                      <span>{stopScanMutation.isPending ? "Stopping..." : "Stop Scan"}</span>
                    </button>
                    <div className="flex items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07] px-3.5 py-2.5">
                      <ArrowPathIcon className="h-4 w-4 animate-spin text-brass-300" />
                      <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                        {activeScan?.status === "running" ? "Scanning" : "Pending"}
                      </span>
                    </div>
                  </div>
                ) : (
                  <button
                    onClick={handleStartScan}
                    disabled={startScanMutation.isPending}
                    className="flex items-center gap-2 rounded-onyx bg-brass-400 px-5 py-2.5 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                  >
                    <PlayIcon className="h-4 w-4" />
                    <span>{startScanMutation.isPending ? "Starting..." : "Start Scan"}</span>
                  </button>
                )}
              </div>
            }
          />

          <ProjectOnboardingCallout
            status={onboardingStatus}
            projectId={projectId}
            onStartScan={handleStartScan}
            isStarting={startScanMutation.isPending}
          />

          <motion.div
            initial="hidden"
            animate="visible"
            variants={{
              visible: { transition: { staggerChildren: 0.08 } },
            }}
          >
            {showScanWorkspace && (
              <motion.div
                variants={{
                  hidden: { opacity: 0, y: 10 },
                  visible: { opacity: 1, y: 0 },
                }}
              >
                <section
                  className="mb-6 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]"
                  aria-label="Live scan activity"
                >
                  <ScanPipeline liveScanData={liveScanData} embedded />
                  <LiveConsole liveScanData={liveScanData} embedded />
                </section>
              </motion.div>
            )}

            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <MetricsDashboard
                stats={stats}
                vulnCounts={vulnCounts}
                totalVulns={totalVulns}
                liveSecurityScore={liveSecurityScore}
                securityScore={securityScore}
                scanCompleted={scanCompleted}
                lastScanDate={stats.last_scan_date}
              />
            </motion.div>

            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
            >
              <div className="flex flex-col gap-6 xl:flex-row">
                <ProjectSidebar
                  project={project}
                  vulnCounts={vulnCounts}
                  securityScore={securityScore}
                  isScanActive={isScanActive}
                  onEdit={() => handleTabChange("settings")}
                  onDelete={() => setShowDeleteModal(true)}
                />

                <div className="min-w-0 flex-1">
                  <div className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011]">
                    <div className="flex overflow-x-auto rounded-t-panel border-b border-gray-800/80">
                      {TABS.map((tab) => (
                        <button
                          key={tab.key}
                          type="button"
                          aria-current={activeTab === tab.key ? "page" : undefined}
                          onClick={() => handleTabChange(tab.key)}
                          className={`flex items-center gap-2 whitespace-nowrap border-b-2 px-5 py-3.5 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400/40 ${
                            activeTab === tab.key
                              ? "border-brass-400 bg-brass-500/[0.04] text-brass-300"
                              : "border-transparent text-gray-500 hover:bg-white/[0.02] hover:text-gray-200"
                          }`}
                        >
                          <tab.icon className="h-4 w-4" />
                          <span>{tab.label}</span>
                        </button>
                      ))}
                    </div>
                    <div className="p-5 sm:p-6">
                      {activeTab === "overview" && (
                        <OverviewTab
                          project={project}
                          stats={stats}
                          vulnCounts={vulnCounts}
                          totalVulns={totalVulns}
                          securityScore={securityScore}
                        />
                      )}
                      {activeTab === "scans" && (
                        <ScanHistoryTab
                          scanHistory={scanHistory}
                          scanHistoryLoading={scanHistoryLoading}
                          onStartScan={handleStartScan}
                          isStarting={startScanMutation.isPending}
                        />
                      )}
                      {activeTab === "settings" && <SettingsTab />}
                    </div>
                  </div>
                </div>
              </div>
            </motion.div>
          </motion.div>

          <DeleteProjectModal
            isOpen={showDeleteModal}
            onClose={() => {
              setShowDeleteModal(false);
              setDeleteConfirmText("");
            }}
            projectName={project.name}
            totalScans={stats.total_scans || 0}
            deleteConfirmText={deleteConfirmText}
            setDeleteConfirmText={setDeleteConfirmText}
            onConfirm={handleDeleteProject}
            isPending={deleteProjectMutation.isPending}
          />
        </div>
      </PageContainer>
    </div>
  );
};

export default ProjectDetails;
