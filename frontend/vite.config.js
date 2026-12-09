import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  optimizeDeps: {
    // Discover lazy-route dependencies at startup. A later optimizer reload
    // would clear the access and refresh tokens held in memory.
    entries: ['index.html', 'src/**/*.{js,jsx}'],
    include: ['@mui/icons-material/HeadphonesRounded'],
  },
  build: {
    rollupOptions: {
      output: { manualChunks: { framework: ['react', 'react-dom/client', 'react-router-dom'] } },
    },
  },
})
