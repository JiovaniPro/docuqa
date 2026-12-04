import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // image Docker légère
  // Le navigateur appelle /api sur la même origine (pas de CORS) ; Next relaie vers FastAPI.
  // En production, Caddy fera ce routage.
  async rewrites() {
    const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  experimental: { proxyTimeout: 180_000 }, // une réponse avec retries peut dépasser 30 s
};

export default nextConfig;
