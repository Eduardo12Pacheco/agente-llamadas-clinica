/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: "../src/clinic_voice_agent/web/static",
    emptyOutDir: true,
    assetsInlineLimit: 0,
  },
  server: {
    port: 22001,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:22005", changeOrigin: false, ws: true },
    },
  },
  test: {
    include: ["src/**/*.{test,spec}.{ts,tsx}"],
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    css: false,
    coverage: { provider: "v8", reporter: ["text", "json-summary"] },
  },
});
