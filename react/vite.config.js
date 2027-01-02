import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: `npm run dev` serves the React app on :5173 and proxies API calls to a running JARVIS (:8765).
// Production: `npm run build` writes dist/, which jarvis/server.py then serves instead of web/.
const JARVIS = process.env.JARVIS_URL || "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": JARVIS,
      "/creations": JARVIS,
      "/videos": JARVIS,
    },
  },
});
