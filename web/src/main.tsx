import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import { LiveKitConversation } from "./conversation/livekit.ts";

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

createRoot(root).render(
  <StrictMode>
    <App conversation={new LiveKitConversation()} />
  </StrictMode>,
);
