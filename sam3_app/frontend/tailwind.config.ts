import type { Config } from 'tailwindcss'

const config: Config = {
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // Track colors
        'track-0': '#FF6B6B',
        'track-1': '#4ECDC4',
        'track-2': '#45B7D1',
        'track-3': '#96CEB4',
        'track-4': '#FFEAA7',
        'track-5': '#DDA0DD',
        'track-6': '#98D8C8',
        'track-7': '#F7DC6F',
        'track-8': '#BB8FCE',
        'track-9': '#F0B27A',
      },
    },
  },
  plugins: [],
}
export default config
