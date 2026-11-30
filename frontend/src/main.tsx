import "./styles/index.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { parseRoute } from "./lib/route";
import { SharedTripPage } from "./pages/SharedTripPage";

const rootElement = document.getElementById("root");
if (!rootElement) throw new Error("Missing #root element");

const route = parseRoute(window.location.pathname);

createRoot(rootElement).render(
  <StrictMode>{route.name === "shared" ? <SharedTripPage slug={route.slug} /> : <App />}</StrictMode>,
);
