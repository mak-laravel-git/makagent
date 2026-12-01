import type { NextConfig } from "next";

// /api/* is forwarded to the Python backend by src/app/api/[...path]/route.ts.
const nextConfig: NextConfig = {
  reactStrictMode: true,
  images: { remotePatterns: [{ protocol: "https", hostname: "maktechgroup.com" }] },
  async redirects() {
    // OAuth callbacks in the backend redirect to the legacy page names.
    return [
      { source: "/app/connections.html", destination: "/app/connections", permanent: false },
      { source: "/index.html", destination: "/", permanent: false },
      { source: "/login.html", destination: "/login", permanent: false },
      { source: "/signup.html", destination: "/signup", permanent: false },
      { source: "/pricing.html", destination: "/pricing", permanent: false },
    ];
  },
};

export default nextConfig;
