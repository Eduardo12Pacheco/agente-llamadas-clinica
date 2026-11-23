import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { createElement } from "react";

export const queryKeys = {
  me: ["me"] as const,
  ready: ["ready"] as const,
  calls: (filters: Record<string, string | number | undefined>) => ["calls", filters] as const,
  call: (id: string) => ["call", id] as const,
  patient: (id: string, clinical: boolean) => ["patient", id, clinical] as const,
  approvals: ["approvals", "pending"] as const,
  appointments: (filters: Record<string, string | undefined>) =>
    ["appointments", filters] as const,
  audit: (filters: Record<string, string | number | undefined>) =>
    ["audit", filters] as const,
  auditVerify: ["audit", "verify"] as const,
  traces: (filters: Record<string, string | number | undefined>) =>
    ["traces", filters] as const,
  trace: (id: number) => ["trace", id] as const,
  evalLatest: ["eval", "latest"] as const,
  evalHistory: ["eval", "history"] as const,
  evalScenarios: ["eval", "scenarios"] as const,
  policyTools: ["policy", "tools"] as const,
  settings: ["settings"] as const,
  sipStatus: ["sip", "status"] as const,
};

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: 1, staleTime: 5_000, refetchOnWindowFocus: false },
    },
  });
}

const sharedClient = createQueryClient();

export function QueryProvider({ children }: { children: ReactNode }) {
  return createElement(QueryClientProvider, { client: sharedClient }, children);
}

export { sharedClient };
