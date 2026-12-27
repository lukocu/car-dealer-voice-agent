import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import { LinkAccess } from "./conversation/access.ts";
import { LiveKitConversation } from "./conversation/livekit.ts";

const root = document.getElementById("root");
if (!root) throw new Error("Brak elementu #root");

const access = new LinkAccess();
const conversation = new LiveKitConversation(access.requestSession);

createRoot(root).render(
  <StrictMode>
    <App conversation={conversation} access={access} />
  </StrictMode>,
);
