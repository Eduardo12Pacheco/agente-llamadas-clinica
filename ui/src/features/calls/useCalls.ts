import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CallFilters } from "../../lib/api";
import { queryKeys } from "../../lib/query";

export function useCalls(filters: CallFilters) {
  return useQuery({
    queryKey: queryKeys.calls(filters as Record<string, string | number | undefined>),
    queryFn: () => api.calls(filters),
    // Live rows use the server-calculated duration; refresh it while a call runs.
    refetchInterval: (query) =>
      query.state.data?.some((call) => call.status === "active") ? 5_000 : false,
  });
}

export function useCall(id: string | null) {
  return useQuery({
    queryKey: queryKeys.call(id ?? ""),
    queryFn: () => api.call(id as string),
    enabled: Boolean(id),
    refetchInterval: (query) => (query.state.data?.status === "active" ? 10_000 : false),
  });
}

export function usePatient(patientId: string | null, includeClinical: boolean) {
  return useQuery({
    queryKey: queryKeys.patient(patientId ?? "", includeClinical),
    queryFn: () => api.patient(patientId as string, includeClinical),
    enabled: Boolean(patientId),
  });
}

export function useCallActions(callId: string | null) {
  const client = useQueryClient();
  const invalidate = () => {
    void client.invalidateQueries({ queryKey: ["calls"] });
    if (callId) void client.invalidateQueries({ queryKey: queryKeys.call(callId) });
  };
  const takeover = useMutation({
    mutationFn: () => api.takeover(callId as string),
    onSuccess: invalidate,
  });
  const returnToAgent = useMutation({
    mutationFn: () => api.returnToAgent(callId as string),
    onSuccess: invalidate,
  });
  const hangup = useMutation({
    mutationFn: () => api.hangup(callId as string),
    onSuccess: invalidate,
  });
  return { takeover, returnToAgent, hangup };
}
