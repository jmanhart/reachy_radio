import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The app's SDK serves static/index.html at "/" but every other file only under "/static/",
// so asset URLs must start with /static/. There are no other routes: anything else 404s.
const ROBOT = process.env.ROBOT_URL ?? "http://reachy-mini.local:8043";

export default defineConfig({
  plugins: [react()],
  base: "/static/",
  build: {
    outDir: "../reachy_radio/static",
    emptyOutDir: true,
  },
  // `pnpm dev` runs the page locally against the real robot's API.
  server: {
    proxy: { "/api": ROBOT },
  },
});
