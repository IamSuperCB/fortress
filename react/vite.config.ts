import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig(({ mode }) => {
  // Each app has its own port, so `--mode multitude` talks to the other one.
  const server = `http://127.0.0.1:${mode === 'multitude' ? 8001 : 8000}`
  return {
    plugins: [react()],
    // The Rich editor's parts are Vue's, which asks to be told what to leave out.
    define: {
      __VUE_OPTIONS_API__: true,
      __VUE_PROD_DEVTOOLS__: false,
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
    },
    server: { proxy: { '/api': server, '/openapi.json': server } },
    build: {
      // Minifying drops the notices that the bundled packages' licences ask to be kept.
      license: { fileName: 'THIRD-PARTY-LICENSES.md' },
    },
  }
})
