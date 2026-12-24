import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  typedRoutes: true,
  // `next dev` trusts only localhost unless other hosts are listed
  allowedDevOrigins: [
    "127.0.0.1",
    ...(process.env.CORS_ORIGINS ?? "")
      .split(",")
      .map((origin) => origin.trim())
      .filter(Boolean)
      .map((origin) => new URL(origin).hostname),
  ],
  // Both write an AGENTS.md into this folder
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default nextConfig;
