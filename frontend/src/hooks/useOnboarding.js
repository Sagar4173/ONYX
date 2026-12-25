import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { onboardingAPI } from "../services/api";

export const ONBOARDING_QUERY_KEY = ["onboarding"];

/**
 * Shared onboarding status query with mutations that keep the cached status
 * in sync. Every mutation returns the full recomputed status from the backend.
 */
export function useOnboarding({ enabled = true } = {}) {
  const queryClient = useQueryClient();

  const applyStatus = (status) => {
    if (status) {
      queryClient.setQueryData(ONBOARDING_QUERY_KEY, status);
    }
    return status;
  };

  const query = useQuery({
    queryKey: ONBOARDING_QUERY_KEY,
    queryFn: () => onboardingAPI.getStatus(),
    enabled: enabled && typeof onboardingAPI?.getStatus === "function",
    staleTime: 10_000,
    retry: 1,
  });

  const dismissMutation = useMutation({
    mutationFn: () => onboardingAPI.dismiss(),
    onSuccess: applyStatus,
  });

  const restartMutation = useMutation({
    mutationFn: () => onboardingAPI.restart(),
    onSuccess: applyStatus,
  });

  const completeStepMutation = useMutation({
    mutationFn: (stepKey) => onboardingAPI.completeStep(stepKey),
    onSuccess: applyStatus,
  });

  return {
    ...query,
    status: query.data,
    dismiss: dismissMutation,
    restart: restartMutation,
    completeStep: completeStepMutation,
  };
}
