/* The Orient Rent Car panel's pages, built into backend/panel/static/panel: one HTML file per page (Django's panel app
   serves it at / and /login/), its scripts and styles under assets/, nothing inline.
   `npm run dev` serves the pages from here and passes /api to Django (manage.py runserver, port 8000). */
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));
const OUT = here("../backend/panel/static/panel");

// PANEL_PREFIX: where on the site the panel lives — nothing: the home page; "marketing" here (deploy/deploy.sh).
// Written without its leading slash: Git Bash on Windows turns "/marketing" into a folder of its own.
const NAME = (process.env.PANEL_PREFIX || "").replace(/^\/+|\/+$/g, "");
const PREFIX = NAME ? `/${NAME}` : "";

export default defineConfig({
  base: `${PREFIX}/static/panel/`,
  plugins: [react()],
  build: {
    outDir: OUT,
    emptyOutDir: true,
    modulePreload: { polyfill: false },
    rolldownOptions: {
      input: { login: here("login.html"), monitor: here("monitor.html") },
      output: {
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
            { name: "shared", test: /src[\\/](lib[\\/]|components[\\/]|demo[\\/]|styles[\\/]base\.css$)/ },
          ],
        },
      },
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
