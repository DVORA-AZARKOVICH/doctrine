import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createClient } from "@/api";
import { DoctrineClientProvider } from "@/hooks/useDoctrineClient";
import "@/tools/builtin";
import "@/styles/global.css";
import App from "./App";

const client = createClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <DoctrineClientProvider client={client}>
      <App demo={import.meta.env.VITE_USE_MOCK === "true"} />
    </DoctrineClientProvider>
  </StrictMode>,
);
