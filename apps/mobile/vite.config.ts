import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [vue()],
  build: { target: "es2022" },
  // plugins/capture is a link in node_modules, and finds Capacitor from there and not from its real folder.
  resolve: { preserveSymlinks: true },
  // `npm run dev` talks to an API running on this computer.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", setupFiles: "tests/setup.ts" },
});
