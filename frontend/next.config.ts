import type { NextConfig } from "next";

// On Vercel, vercel.json sends /api to the API before Next.js sees it. Everywhere else Next.js
// forwards it, to an address read at build time.
const api = process.env.NEXT_PUBLIC_API_URL || (process.env.VERCEL ? "" : "http://localhost:8000");

const nextConfig: NextConfig = {
  // `next start` serves a normal build; the Docker image asks for the self-contained one.
  output: process.env.STANDALONE ? "standalone" : undefined,
  // The browser only ever talks to our own domain. Called directly, an API on another domain
  // would set a third-party cookie, which Safari blocks: sign-in would fail on iPhones.
  rewrites: async () => (api ? [{ source: "/api/:path*", destination: `${api}/api/:path*` }] : []),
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
