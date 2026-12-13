import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // `next start` serves a normal build; the Docker image asks for the self-contained one.
  output: process.env.STANDALONE ? "standalone" : undefined,
  // Same-origin API: the session cookie stays first-party and no CORS is needed.
  rewrites: async () => [{ source: "/api/:path*", destination: `${backend}/api/:path*` }],
  headers: async () => [
    {
      source: "/sw.js",
      headers: [{ key: "Cache-Control", value: "no-cache, no-store, must-revalidate" }],
    },
  ],
  // Comma-separated hosts allowed to load dev assets, e.g. your laptop's LAN address.
  allowedDevOrigins: process.env.DEV_ORIGINS?.split(","),
  turbopack: {
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
