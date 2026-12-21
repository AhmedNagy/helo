import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

declare const process: { env: Record<string, string | undefined> };

// `npm run dev` serves the app on 5173 and passes /api to `helo serve` on 8400.
// HELO_SERVER names another address, such as one started with --port.
// `npm run build` writes dist/, which `helo serve` serves itself.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { "/api": { target: process.env.HELO_SERVER ?? "http://localhost:8400", changeOrigin: true } } },
  build: { outDir: "dist", emptyOutDir: true, target: "es2022" },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], css: false },
});
