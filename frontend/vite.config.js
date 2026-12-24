import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteSingleFile } from "vite-plugin-singlefile";

// `npm run build` makes the app that the Python server hands out.
// `npm run build:demo` makes one HTML file with the recorded vivas, which needs no server.
export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === "demo" ? [viteSingleFile()] : [])],
  build: { outDir: mode === "demo" ? "dist-demo" : "dist" },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
}));
