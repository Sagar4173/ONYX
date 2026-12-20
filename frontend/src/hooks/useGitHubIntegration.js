import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { githubIntegrationAPI } from "../services/api";
import { getGitHubCallbackNotice, stripGitHubCallbackParams } from "../utils/githubIntegration";

export function useGitHubIntegration({ redirect } = {}) {
  const queryClient = useQueryClient();
  const navigate =
    redirect ||
    ((url) => {
      if (url && typeof window !== "undefined") window.location.assign(url);
    });
  const statusQuery = useQuery({
    queryKey: ["githubIntegrationStatus"],
    queryFn: githubIntegrationAPI.getStatus,
    staleTime: 30000,
    retry: false,
  });
  const status = statusQuery.data || null;
  const configured = Boolean(status?.configured);
  const state = !status
    ? statusQuery.isLoading
      ? "loading"
      : "unconfigured"
    : configured
      ? status.state || "disconnected"
      : "unconfigured";

  const connectMutation = useMutation({
    mutationFn: (returnTo) => githubIntegrationAPI.connect(returnTo),
    onSuccess: (data) => {
      if (data?.authorize_url) navigate(data.authorize_url);
    },
  });
  const disconnectMutation = useMutation({
    mutationFn: (confirm = false) => githubIntegrationAPI.disconnect(confirm),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["githubIntegrationStatus"] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project"] });
    },
  });

  return {
    statusQuery,
    status,
    configured,
    state,
    connection: status?.connection || null,
    dependentProjects: status?.dependent_projects || [],
    connectMutation,
    disconnectMutation,
  };
}

export function useGitHubCallbackNotice() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    if (!searchParams.has("github")) return;
    setNotice(getGitHubCallbackNotice(searchParams));
    setSearchParams(stripGitHubCallbackParams(searchParams), { replace: true });
    queryClient.invalidateQueries({ queryKey: ["githubIntegrationStatus"] });
  }, [searchParams, setSearchParams, queryClient]);

  return notice;
}
