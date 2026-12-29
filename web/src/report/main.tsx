import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Report } from "./Report.tsx";
import { results } from "./results.ts";

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

createRoot(root).render(
  <StrictMode>
    <Report results={results} />
  </StrictMode>,
);
