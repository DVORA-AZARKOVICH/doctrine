import { createContext, useContext, type ReactNode } from "react";
import type { DoctrineClient } from "@/api";

const ClientContext = createContext<DoctrineClient | null>(null);

/** Provides the transport to the tree; tests and stories pass their own. */
export function DoctrineClientProvider({ client, children }: { client: DoctrineClient; children: ReactNode }) {
  return <ClientContext.Provider value={client}>{children}</ClientContext.Provider>;
}

export function useDoctrineClient(): DoctrineClient {
  const client = useContext(ClientContext);
  if (!client) throw new Error("useDoctrineClient must be used inside <DoctrineClientProvider>");
  return client;
}
