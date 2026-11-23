import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { createElement } from "react";

export const queryKeys = {
  me: ["me"] as const,
  ready: ["ready"] as const,
  calls: (filters: Record<string, string | number | undefined>) => ["calls", filters] as const,
  call: (id: string) => ["call", id] as const,
  patient: (id: string, clinical: boolean) => ["patient", id, clinical] as const,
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
