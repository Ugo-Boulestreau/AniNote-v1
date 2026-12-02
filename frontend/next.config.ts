import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  devIndicators: false,
  // Les pages Watching sont lues à la suite en respectant la cadence AniList.
  experimental: { proxyTimeout: 300_000 },
  logging: { incomingRequests: { ignore: [/^\/api\/anilist\/account\/callback(?:\?|$)/] } },
  async rewrites() {
    const api = (process.env.NEXT_PUBLIC_ANINOTE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
    return [{
      source: "/api/anilist/account/:path*",
      destination: `${api}/api/anilist/account/:path*`,
    }];
  },
};

export default nextConfig;
