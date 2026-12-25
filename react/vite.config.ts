import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  build: {
    // Minifying drops the notices that the bundled packages' licences ask to be kept.
    license: { fileName: 'THIRD-PARTY-LICENSES.md' },
  },
})
