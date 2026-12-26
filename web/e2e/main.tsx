import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "../src/App.tsx";
import { ScriptedConversation } from "../src/conversation/scripted.ts";

declare global {
  interface Window {
    conversation: ScriptedConversation;
  }
}

// Test steruje rozmową przez `window.conversation`. Ta strona nie trafia do gotowej wersji.
window.conversation = new ScriptedConversation();
const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");
createRoot(root).render(
  <StrictMode>
    <App conversation={window.conversation} />
  </StrictMode>,
);
