import { useCallback, useEffect, useReducer, useRef } from "react";
import type { Echelon, RunMode } from "@/api";
import { initialRun, runReducer } from "@/domain/trace";
import { useDoctrineClient } from "./useDoctrineClient";

/**
 * Runs one question at a time against the client and folds its events into
 * RunState. mode "agent" calls Claude (/api/ask); "retrieval" runs the
 * searches only (/api/retrieve) and costs one embedding per search;
 * "session" waits for an open Claude Code session to answer (/api/session-ask).
 */
export function useAsk() {
  const client = useDoctrineClient();
  const [run, dispatch] = useReducer(runReducer, initialRun);
  const controller = useRef<AbortController | null>(null);

  const cancel = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
    dispatch({ type: "cancel", at: Date.now() });
  }, []);

  const ask = useCallback(async (question: string, scope: Echelon | undefined, mode: RunMode) => {
    controller.current?.abort();
    const ac = new AbortController();
    controller.current = ac;
    dispatch({ type: "start", question, scope, mode, at: Date.now() });
    const request = { question, scope };
    const stream = mode === "agent" ? client.ask(request, ac.signal)
      : mode === "session" ? client.askSession(request, ac.signal)
        : client.retrieve(request, ac.signal);
    try {
      for await (const event of stream) {
        if (ac.signal.aborted) return;
        dispatch({ type: "event", event, at: Date.now() });
      }
    } catch (err) {
      if (ac.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
      dispatch({ type: "fail", message: err instanceof Error ? err.message : String(err), at: Date.now() });
    } finally {
      if (controller.current === ac) controller.current = null;
    }
  }, [client]);

  useEffect(() => () => controller.current?.abort(), []);

  return { run, ask, cancel, reset: () => dispatch({ type: "reset" }) };
}
