import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

/**
 * Unit tests for the mobile app's plain TypeScript: the modules under `src/`
 * that do not import React Native (helpers, stores, view logic split out of
 * screens). Screens and components need a device and are checked by
 * `tsc` and `expo export` instead.
 */
export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
  },
});
