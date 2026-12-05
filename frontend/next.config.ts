import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // image Docker légère
  // Photos des vitrines. Elles partent directement du CDN (loader dans components/shop/Photo) ;
  // cette liste borne ce que l'optimiseur de Next accepterait sans ce loader.
  images: { remotePatterns: [{ protocol: "https", hostname: "images.unsplash.com", pathname: "/photo-*" }] },
  // Le navigateur appelle /api sur la même origine (pas de CORS) ; Next relaie vers FastAPI.
  // En production, Caddy fera ce routage.
  async rewrites() {
    const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  experimental: { proxyTimeout: 180_000 }, // une réponse avec retries peut dépasser 30 s
};

export default nextConfig;
