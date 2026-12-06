import { useQuery } from "@tanstack/react-query";
import { BeakerIcon, LockClosedIcon } from "@heroicons/react/24/outline";
import { useAuth } from "../components/auth";
import { mlAPI } from "../services/api";
import { PageContainer, PageHeader, ErrorState, LoadingState } from "../layouts/UIComponents";
import MLStatusPanel from "../components/admin/MLStatusPanel";
import MLTrainPanel from "../components/admin/MLTrainPanel";
import MLAnomaliesPanel from "../components/admin/MLAnomaliesPanel";

const MLDashboard = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin" || user?.role === "ADMIN";

  const statusQuery = useQuery({
    queryKey: ["ml-status"],
    queryFn: mlAPI.getStatus,
    enabled: isAdmin,
    refetchInterval: 30000,
    staleTime: 30000,
    retry: false,
  });

  const anomaliesQuery = useQuery({
    queryKey: ["ml-anomalies"],
    queryFn: mlAPI.getAnomalies,
    enabled: isAdmin,
    refetchInterval: 30000,
    staleTime: 30000,
    retry: false,
  });

  if (!isAdmin) {
    return (
      <PageContainer>
        <div className="mx-auto mt-16 max-w-2xl rounded-panel border border-gray-800 bg-[#0e1011] p-8 text-center">
          <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-onyx border border-red-500/25 bg-red-500/10">
            <LockClosedIcon className="h-8 w-8 text-red-300" />
          </div>
          <h2 className="font-display text-2xl tracking-tight text-white">Admin Access Required</h2>
          <p className="mt-3 text-sm text-gray-400">
            This area is restricted to administrators only.
          </p>
          <p className="mt-4 text-xs text-gray-500">
            Your current role:{" "}
            <span className="font-mono uppercase tracking-eyebrow text-brass-300">
              {user?.role || "Unknown"}
            </span>
          </p>
        </div>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <div className="relative z-10 mx-auto max-w-7xl">
        <PageHeader
          title="ML Dashboard"
          description="Anomaly detection model status, training, and recent alerts"
          icon={BeakerIcon}
          breadcrumb={["Admin", "ML Dashboard"]}
        />

        <div className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
          <h2 className="mb-4 font-display text-lg tracking-tight text-white">
            Model Status &amp; Training
          </h2>
          {statusQuery.isLoading ? (
            <LoadingState message="Loading ML status..." cards={3} />
          ) : statusQuery.isError ? (
            <ErrorState
              title="Failed to load ML status"
              message={statusQuery.error?.response?.data?.detail || statusQuery.error?.message}
              onRetry={() => statusQuery.refetch()}
            />
          ) : (
            <div className="space-y-6">
              <MLStatusPanel status={statusQuery.data} />
              <div className="border-t border-gray-800/70 pt-4">
                <MLTrainPanel status={statusQuery.data} />
              </div>
            </div>
          )}
        </div>

        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
          <h2 className="mb-4 font-display text-lg tracking-tight text-white">Recent Anomalies</h2>
          {anomaliesQuery.isLoading ? (
            <LoadingState message="Loading anomaly data..." cards={2} />
          ) : anomaliesQuery.isError ? (
            <ErrorState
              title="Failed to load anomaly data"
              message={
                anomaliesQuery.error?.response?.data?.detail || anomaliesQuery.error?.message
              }
              onRetry={() => anomaliesQuery.refetch()}
            />
          ) : (
            <MLAnomaliesPanel data={anomaliesQuery.data} />
          )}
        </div>
      </div>
    </PageContainer>
  );
};

export default MLDashboard;
