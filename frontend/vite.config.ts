import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: `npm run dev` serves on http://127.0.0.1:5173 and proxies /api to the Python backend on 8000.
// Build: output goes to frontend/dist, which the backend serves at http://127.0.0.1:8000.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: false } },
  },
  build: { outDir: "dist", assetsDir: "assets", sourcemap: false, emptyOutDir: true },
});
