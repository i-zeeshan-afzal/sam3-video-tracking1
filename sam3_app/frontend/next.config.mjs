/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Enable standalone output for Docker
  output: 'standalone',
  // Allow images from backend
  images: {
    remotePatterns: [
      {
        protocol: 'http',
        hostname: 'localhost',
        port: '8000',
        pathname: '/api/**',
      },
      {
        protocol: 'http',
        hostname: 'backend',
        port: '8000',
        pathname: '/api/**',
      },
      // RunPod proxy URLs (https://<pod-id>-8000.proxy.runpod.net)
      {
        protocol: 'https',
        hostname: '*.proxy.runpod.net',
        pathname: '/api/**',
      },
    ],
  },
  // Webpack config for p5.js
  webpack: (config, { isServer }) => {
    if (!isServer) {
      config.resolve.fallback = {
        ...config.resolve.fallback,
        fs: false,
      }
    }
    return config
  },
}

export default nextConfig
