import { useEffect, useState } from "react";
import type { CorpusDocument, Echelon, GraphStatus } from "@/api";
import { useDoctrineClient } from "./useDoctrineClient";

export interface Corpus {
  documents: CorpusDocument[];
  echelons: Echelon[];
  graph: GraphStatus | null;
  status: "loading" | "ready" | "offline";
}

/** Corpus metadata the UI needs up front: manuals, echelon ladder, graph status. */
export function useCorpus(): Corpus {
  const client = useDoctrineClient();
  const [corpus, setCorpus] = useState<Corpus>({ documents: [], echelons: [], graph: null, status: "loading" });

  useEffect(() => {
    const ac = new AbortController();
    Promise.all([
      client.documents(ac.signal),
      client.echelons(ac.signal),
      client.graphStatus(ac.signal).catch(() => null),
    ])
      .then(([documents, echelons, graph]) => setCorpus({ documents, echelons, graph, status: "ready" }))
      .catch(() => {
        if (!ac.signal.aborted) setCorpus((c) => ({ ...c, status: "offline" }));
      });
    return () => ac.abort();
  }, [client]);

  return corpus;
}
