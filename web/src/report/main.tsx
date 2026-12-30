import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Report } from "./Report.tsx";
import { fifth, fifthMistakes, fourth, fourthMistakes, results, second, secondMistakes, third, thirdMistakes } from "./results.ts";

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

createRoot(root).render(
  <StrictMode>
    <Report
      results={results}
      second={second}
      secondMistakes={secondMistakes}
      third={third}
      thirdMistakes={thirdMistakes}
      fourth={fourth}
      fourthMistakes={fourthMistakes}
      fifth={fifth}
      fifthMistakes={fifthMistakes}
    />
  </StrictMode>,
);
