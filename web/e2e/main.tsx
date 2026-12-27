import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "../src/App.tsx";
import { ScriptedAccess, ScriptedConversation } from "../src/conversation/scripted.ts";

declare global {
  interface Window {
    conversation: ScriptedConversation;
    access: ScriptedAccess;
  }
}

// Test steruje rozmową przez `window.conversation` i `window.access`. Ta strona nie trafia do gotowej wersji.
window.conversation = new ScriptedConversation();
window.access = new ScriptedAccess();
const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");
createRoot(root).render(
  <StrictMode>
    <App conversation={window.conversation} access={window.access} />
  </StrictMode>,
);
