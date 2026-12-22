import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The backend runs on :8000; the dev server forwards /api to it.
// Vitest picks this file up too and runs tests in Node (its default environment).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
});
