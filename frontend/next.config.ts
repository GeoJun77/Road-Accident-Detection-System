import type { NextConfig } from "next";

// The browser calls /api/... on the front end's own origin; Next.js forwards it to FastAPI.
// One origin means no CORS setup and no API address baked into the client code.
// API_URL is read when the server starts (dev) or at build time (production image).
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  output: "standalone", // small self-contained server for the Docker image
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
