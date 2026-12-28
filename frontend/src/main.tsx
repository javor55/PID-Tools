import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { startLocaleSync } from "./localeSync";
import { queryClient as qc } from "./queryClient";
import "./styles/tokens.css";
import "./styles/app.css";
import "./styles/toasts.css";

startLocaleSync();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
