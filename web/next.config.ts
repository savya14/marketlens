import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

const config: NextConfig = {
  // A server with only the files it needs, for the Docker image.
  output: "standalone",
  // web/ has its own lockfile; without this Next may take a folder above it as the root.
  turbopack: { root: import.meta.dirname },
  outputFileTracingRoot: import.meta.dirname,
  poweredByHeader: false,
  // Without these two `next dev` writes an AGENTS.md into this folder at every start.
  agentRules: false,
  experimental: { agentUpgrade: false },
};

/**
 * The browser asks its own origin for /v1. In production Caddy sends that to the API; `next dev` has
 * no Caddy, so it forwards the calls itself. Never in a build: there the routes are Caddy's alone.
 */
export default function nextConfig(phase: string): NextConfig {
  if (phase !== PHASE_DEVELOPMENT_SERVER) return config;
  const api = process.env.API_BASE_URL ?? "http://localhost:8000";
  return {
    ...config,
    rewrites: async () => [{ source: "/v1/:path*", destination: `${api}/v1/:path*` }],
  };
}
