import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

declare const process: { env: Record<string, string | undefined> };

// The dev server forwards /api to the backend (default :8000; override with API_TARGET).
// Vitest picks this file up too and runs tests in Node (its default environment).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": process.env.API_TARGET ?? "http://127.0.0.1:8000" } },
});
