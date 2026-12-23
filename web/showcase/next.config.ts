import path from "node:path";
import type { NextConfig } from "next";

const web = path.join(import.meta.dirname, "..");

/**
 * The showcase site (docs/specs/launch.md 7): finished pages for GitHub Pages, made by a second Next
 * app that uses the components and packages of the real one. Build it with `make showcase`.
 */
const config: NextConfig = {
  // Files instead of a server. The pages ask the API while they are built, and never again.
  output: "export",
  // https://savya14.github.io/marketlens/
  basePath: "/marketlens",
  // /companies/NVDA/index.html: a plain file server finds it.
  trailingSlash: true,
  turbopack: { root: web },
  outputFileTracingRoot: web,
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default config;
