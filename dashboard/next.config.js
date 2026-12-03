/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  reactStrictMode: true,
  experimental: {
    optimizePackageImports: ['lucide-react', 'recharts'],
  },
  images: {
    remotePatterns: [
      {
        protocol: 'https',
        hostname: '**',
      },
    ],
  },
  async rewrites() {
    // Same-origin proxy for the whole gateway API. More specific service
    // rewrites go first to avoid CORS when UI calls data/features/ML-direct
    // endpoints that are not proxied by nexus-api gateway.
    const gw = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:9000';
    const data = process.env.NEXT_PUBLIC_DATA_URL || 'http://127.0.0.1:9001';
    const feat = process.env.NEXT_PUBLIC_FEATURES_URL || 'http://127.0.0.1:9002';
    const ml = process.env.NEXT_PUBLIC_ML_URL || 'http://127.0.0.1:9003';
    return [
      { source: '/api/data/:path*', destination: `${data}/api/data/:path*` },
      { source: '/api/features/:path*', destination: `${feat}/api/features/:path*` },
      { source: '/api/ml/retrain/:path*', destination: `${ml}/api/ml/retrain/:path*` },
      { source: '/api/ml/models/:path*', destination: `${ml}/api/ml/models/:path*` },
      { source: '/svc-health/data', destination: `${data}/health` },
      { source: '/svc-health/features', destination: `${feat}/health` },
      { source: '/svc-health/ml', destination: `${ml}/health` },
      { source: '/svc-health/api', destination: `${gw}/health` },
      {
        source: '/api/:path*',
        destination: `${gw}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
