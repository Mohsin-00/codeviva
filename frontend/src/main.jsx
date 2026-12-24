import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/mona-sans/wdth.css";
import "@fontsource/commit-mono/400.css";
import "@fontsource/commit-mono/700.css";
import "./styles/base.css";
import "./styles/frame.css";
import "./styles/class.css";
import "./styles/viva.css";
import "./styles/map.css";
import "./styles/live.css";
import "./styles/print.css";
import App from "./App.jsx";
import { applyTheme } from "./theme.js";

applyTheme();
createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
