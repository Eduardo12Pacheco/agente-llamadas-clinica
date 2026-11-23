import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Approval } from "../../lib/api";
import { queryKeys } from "../../lib/query";

export function useApprovals() {
  return useQuery({
    queryKey: queryKeys.approvals,
    queryFn: () => api.approvals(),
    refetchInterval: 30_000,
  });
}

export function useApprovalDecision() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: "approve" | "reject";
      reason?: string;
    }) => api.decideApproval(id, decision, reason),
    onMutate: async ({ id }) => {
      await client.cancelQueries({ queryKey: queryKeys.approvals });
      const previous = client.getQueryData<Approval[]>(queryKeys.approvals);
      client.setQueryData<Approval[]>(queryKeys.approvals, (current) =>
        (current ?? []).filter((approval) => approval.id !== id),
      );
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) client.setQueryData(queryKeys.approvals, context.previous);
    },
    onSettled: () => {
      void client.invalidateQueries({ queryKey: queryKeys.approvals });
    },
  });
}
