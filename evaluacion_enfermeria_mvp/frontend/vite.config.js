
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  preview: {
    allowedHosts: [
      'fundacionsantafedebogota-634a4038.up.railway.app'
    ],
  },
});
''
