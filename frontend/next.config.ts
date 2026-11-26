import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  output: "standalone",
  // The authenticated app renders in the browser (see src/app/(app)/layout.tsx), so implicit
  // instant-navigation validation of every page would only report the browser-only boundary.
  // Segments can still opt in with `export const instant = true`.
  experimental: { instantInsights: { validationLevel: "manual-warning" } },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
