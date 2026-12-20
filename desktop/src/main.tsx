import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { ShellBoundary } from "./desktop/ShellBoundary";
import { installIsolation } from "./desktop/isolation";
import { ConnectionProvider } from "./api/connection";
import { initPrefs } from "./utils/prefs";
import "./styles/theme.css";
import "./styles/global.css";
import "./components/ui/ui.css";
import "./styles/desktop.css";
import "./styles/business.css";
import "./styles/header.css";
import "./styles/pickers.css";
import "./styles/interaction.css";
import "./layouts/sidebar.css";

initPrefs();
installIsolation();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ShellBoundary><ConnectionProvider><App /></ConnectionProvider></ShellBoundary>
  </StrictMode>
);
