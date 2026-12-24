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
import toast from "react-hot-toast";
import { projectsAPI, reportsAPI } from "../../services/api";
import { normalizeProjectScanners } from "../../utils/scanTypes";
import { PageContainer, PageHeader } from "../../layouts";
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
  const hasShownCompletionToast = useRef(false);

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
    if (activeScan || isPolling) return;
    const reports = scanHistory?.reports || [];
    const active = reports.find((report) =>
      ["running", "pending", "in_progress"].includes(report.status)
    );
    if (!active?.scan_id) return;
    setActiveScan({
      scan_id: active.scan_id,
      status: active.status,
      project_name: active.project_name || project?.name,
      started_at: active.created_at,
      current_scanner: active.current_scanner || "Reattaching to active scan...",
      progress: active.progress || 0,
      scan_types: active.scan_types,
    });
    setScanProgress(active.progress || 0);
    setIsPolling(true);
  }, [scanHistory, activeScan, isPolling, project?.name]);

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

  const pollScanStatus = useCallback(async () => {
    if (!activeScan?.scan_id || !isPolling) return;
    try {
      const status = await reportsAPI.getScanStatus(activeScan.scan_id);
      if (status) {
        setScanProgress(status.progress || 0);
        if (Array.isArray(status.log) && status.log.length > 0) setScanLog(status.log);
        setActiveScan((prev) => ({
          ...prev,
          status: status.status || prev?.status,
          progress: status.progress || prev?.progress,
          current_scanner: status.current_scanner || prev?.current_scanner,
          total_findings: status.total_findings,
          findings_by_severity: status.findings_by_severity,
          scan_types: status.scan_types ?? prev?.scan_types,
          tools_used: status.tools_used ?? prev?.tools_used,
          failed_tools: status.failed_tools ?? prev?.failed_tools,
          failed_stages: status.failed_stages ?? prev?.failed_stages,
          stage_coverage: status.stage_coverage ?? prev?.stage_coverage,
        }));
        if (
          status.status === "completed" ||
          status.status === "partial" ||
          status.status === "failed" ||
          status.status === "cancelled"
        ) {
          setIsPolling(false);
          if (!hasShownCompletionToast.current) {
            hasShownCompletionToast.current = true;
            if (status.status === "completed") {
              const criticalHigh =
                (status.findings_by_severity?.critical || 0) +
                (status.findings_by_severity?.high || 0);
              if (criticalHigh > 0)
                toast.error(
                  `Scan completed with ${criticalHigh} critical/high severity issues! Total: ${status.total_findings || 0} findings.`,
                  { duration: 5000 }
                );
              else if (status.total_findings > 0)
                toast.success(
                  `Scan completed! Found ${status.total_findings} findings (no critical/high issues).`,
                  { duration: 4000 }
                );
              else toast.success("Scan completed! No security issues found.", { duration: 4000 });
            } else if (status.status === "partial") {
              toast(
                "Scan finished partially: some scanners failed, so findings may be incomplete.",
                { icon: "info", duration: 5000 }
              );
            } else if (status.status === "cancelled") {
              toast("Scan was cancelled.", { icon: "info" });
            } else {
              toast.error(status.error_message || "Scan failed.");
            }
          }
          const completedTime = new Date().toISOString();
          const finalProgress =
            status.status === "completed" || status.status === "partial"
              ? 100
              : status.progress || 0;
          setActiveScan((prev) => ({
            ...prev,
            ...status,
            started_at: prev?.started_at,
            report_id: status.id || prev?.scan_id,
            status: status.status,
            progress: finalProgress,
            total_findings: status.total_findings || 0,
            findings_by_severity: status.findings_by_severity || {},
            error_message: status.error_message || null,
            completed_at: completedTime,
          }));
          setScanProgress(finalProgress);
          setScanCompleted(true);
          setTimeout(() => {
            queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
            queryClient.invalidateQueries({ queryKey: ["project", projectId] });
            queryClient.invalidateQueries({ queryKey: ["projectAnalytics", projectId] });
            queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
            queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
            refetchProject();
            refetchScanHistory();
            refetchAnalytics();
          }, 1000);
        }
      }
    } catch (error) {
      console.error("Error polling scan status:", error);
    }
  }, [
    activeScan?.scan_id,
    isPolling,
    projectId,
    queryClient,
    refetchAnalytics,
    refetchProject,
    refetchScanHistory,
  ]);

  useEffect(() => {
    let interval;
    if (isPolling && activeScan?.scan_id) {
      pollScanStatus();
      interval = setInterval(pollScanStatus, 2000);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [isPolling, activeScan?.scan_id, pollScanStatus]);

  const startScanMutation = useMutation({
    mutationFn: (scanData) => reportsAPI.startScan(scanData),
    onSuccess: (data) => {
      toast.success("Security scan started! Monitoring progress...");
      hasShownCompletionToast.current = false;
      setScanCompleted(false);
      setScanLog([]);
      setActiveScan({
        scan_id: data.scan_id,
        status: data.status || "pending",
        project_name: data.project_name,
        started_at: new Date().toISOString(),
        current_scanner: "Initializing...",
        progress: 0,
        scan_types: data.scan_types,
      });
      setScanProgress(0);
      setIsPolling(true);
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
    },
    onError: (error) => toast.error(error.message || "Failed to start scan"),
  });

  const stopScanMutation = useMutation({
    mutationFn: (scanId) => reportsAPI.stopScan(scanId),
    onSuccess: () => {
      toast("Scan stopped.", { icon: "info" });
      setActiveScan(null);
      setScanProgress(0);
      setIsPolling(false);
      hasShownCompletionToast.current = false;
      queryClient.invalidateQueries({ queryKey: ["projectScans", projectId] });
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
      navigate("/projects");
    },
    onError: (error) => toast.error(error.message || "Failed to delete project"),
  });

  const handleStartScan = () => {
    if (!project || activeScan) return;
    startScanMutation.mutate({
      repository_url: project.repository?.url,
      branch: project.repository?.branch || "main",
      scan_types: normalizeProjectScanners(project.scan_config?.enabled_scanners),
      dast_target_url: project.scan_config?.dast_target_url || undefined,
      host_audit_enabled: Boolean(project.scan_config?.host_audit_enabled),
      project_id: projectId,
    });
  };

  const handleStopScan = () => {
    if (activeScan?.scan_id) stopScanMutation.mutate(activeScan.scan_id);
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
      (r) => (r.status === "running" || r.status === "pending") && r.scan_id !== activeScan?.scan_id
    ) || [];
  const isScanActive =
    !scanCompleted &&
    ((activeScan &&
      activeScan.status !== "completed" &&
      activeScan.status !== "partial" &&
      activeScan.status !== "failed" &&
      activeScan.status !== "cancelled") ||
      runningScans.length > 0);
  const showScanWorkspace = Boolean(
    activeScan || isScanActive || scanCompleted || scanLog.length > 0
  );

  const liveScanData = {
    activeScan,
    scanProgress,
    scanCompleted,
    isScanActive,
    isStopping: stopScanMutation.isPending,
    isStarting: startScanMutation.isPending,
    onStopScan: handleStopScan,
    onStartScan: handleStartScan,
    scanLog,
    onDismiss: () => {
      setActiveScan(null);
      setScanCompleted(false);
      setScanProgress(0);
      setScanLog([]);
    },
    onRunNewScan: () => {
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
