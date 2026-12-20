import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { readSgBasemap, readSgRoads } from "./local-sg-basemap.mjs";

export default defineConfig({
  base: "./",
  plugins: [react()],
  define: { __SG_BASEMAP_POLYGONS__: JSON.stringify(readSgBasemap()), __SG_OSM_ROADS__: JSON.stringify(readSgRoads()) },
  server: {
    host: "127.0.0.1", port: 1420, strictPort: true,
    watch: { ignored: ["**/src-tauri/target/**", "**/artifacts/windows/**"] },
  },
});
