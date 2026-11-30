import "./styles/index.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MotionConfig } from "motion/react";
import App from "./App";
import { parseRoute } from "./lib/route";
import { SharedTripPage } from "./pages/SharedTripPage";

const rootElement = document.getElementById("root");
if (!rootElement) throw new Error("Missing #root element");

const route = parseRoute(window.location.pathname);

createRoot(rootElement).render(
  <StrictMode>
    {/* Every motion animation follows the OS "reduce motion" setting. */}
    <MotionConfig reducedMotion="user">
      {route.name === "shared" ? <SharedTripPage slug={route.slug} /> : <App />}
    </MotionConfig>
  </StrictMode>,
);
