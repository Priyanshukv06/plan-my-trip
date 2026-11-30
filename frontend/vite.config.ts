/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const API_TARGET = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    // MapLibre is one ~1.1 MB (300 kB gzip) chunk. It is lazy-loaded after first paint, so the
    // default 500 kB warning doesn't apply; the limit still catches growth in the main bundle.
    chunkSizeWarningLimit: 1200,
  },
  server: {
    port: 5173,
    // In dev, the browser calls same-origin /api/* and Vite forwards it to FastAPI.
    proxy: {
      "/api": { target: API_TARGET, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/setupTests.ts"],
    css: false,
  },
});
