import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Dev: /api is proxied to the FastAPI server (python -m uvicorn server.api:app).
// `--mode mock` (.env.mock) runs the whole UI on recorded demo data instead.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: true } },
  },
  // The 3D graph chunk (three.js) is lazy-loaded; only the graph tab pays for it.
  build: { chunkSizeWarningLimit: 1600 },
  test: { environment: "node" },
});
