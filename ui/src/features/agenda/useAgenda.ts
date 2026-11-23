import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";

export interface AgendaFilters {
  from: string;
  to: string;
  branch?: string;
  practitioner?: string;
}

export function useAgenda(filters: AgendaFilters, enabled = true) {
  return useQuery({
    queryKey: queryKeys.appointments(filters as unknown as Record<string, string | undefined>),
    queryFn: () => api.appointments(filters),
    enabled,
  });
}
