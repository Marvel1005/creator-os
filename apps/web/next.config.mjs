/** @type {import('next').NextConfig} */
const apiTarget = process.env.API_PROXY_TARGET || "http://127.0.0.1:8000";

const nextConfig = {
  ...(process.env.NEXT_OUTPUT_STANDALONE === "true" ? { output: "standalone" } : {}),
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiTarget}/api/:path*` }];
  },
  experimental: {
    turbopackPluginRuntimeStrategy: "workerThreads",
    // Synchronous local-model generation routinely exceeds the 30s default.
    proxyTimeout: 180000,
  },
};

export default nextConfig;
