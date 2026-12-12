import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(__dirname, "../backlot/ui");

function copyBoardHtmlPlugin(): Plugin {
  return {
    name: "openmontage-copy-board-html",
    closeBundle() {
      const indexHtml = path.join(outDir, "index.html");
      const boardHtml = path.join(outDir, "board.html");
      if (fs.existsSync(indexHtml)) {
        fs.copyFileSync(indexHtml, boardHtml);
      }
    },
  };
}

export default defineConfig({
  base: "/ui/",
  plugins: [react(), copyBoardHtmlPlugin()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:4891",
      "/thumb": "http://127.0.0.1:4891",
      "/media": "http://127.0.0.1:4891",
      "/samples": "http://127.0.0.1:4891",
      "/preview": "http://127.0.0.1:4891",
    },
  },
  build: {
    outDir,
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/react-dom") || id.includes("node_modules/react/")) {
            return "react";
          }
          if (id.includes("node_modules/three")) {
            return "three";
          }
          if (id.includes("node_modules/motion") || id.includes("node_modules/framer-motion")) {
            return "motion";
          }
          return undefined;
        },
      },
    },
  },
});
