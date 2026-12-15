import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: "react_vendor",
              test: /[\\/]node_modules[\\/](?:react|react-dom|react-router-dom)[\\/]/,
              priority: 20,
            },
            {
              name: "flow_vendor",
              test: /[\\/]node_modules[\\/]@xyflow[\\/]react[\\/]/,
              priority: 15,
            },
            {
              name: "three_vendor",
              test: /[\\/]node_modules[\\/]three[\\/]/,
              priority: 15,
            },
            {
              name: "charts_vendor",
              test: /[\\/]node_modules[\\/]recharts[\\/]/,
              priority: 15,
            },
          ],
        },
      },
    },
  },
});
