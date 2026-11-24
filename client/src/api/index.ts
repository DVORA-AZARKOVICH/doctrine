import type { DoctrineClient } from "./DoctrineClient";
import { HttpDoctrineClient } from "./httpClient";
import { MockDoctrineClient } from "./mockClient";

export type { DoctrineClient } from "./DoctrineClient";
export { ApiError } from "./DoctrineClient";
export * from "./types";

/** Picks the transport from the build env (.env / .env.mock). */
export function createClient(env: ImportMetaEnv = import.meta.env): DoctrineClient {
  if (env.VITE_USE_MOCK === "true") return new MockDoctrineClient();
  return new HttpDoctrineClient(env.VITE_API_BASE ?? "");
}
