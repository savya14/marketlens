import type { NextConfig } from "next";

const config: NextConfig = {
  // A server with only the files it needs, for the Docker image.
  output: "standalone",
  // web/ has its own lockfile; without this Next may take a folder above it as the root.
  turbopack: { root: import.meta.dirname },
  outputFileTracingRoot: import.meta.dirname,
  poweredByHeader: false,
};

export default config;
