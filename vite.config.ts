import { defineConfig } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';

const backend = { target: 'http://127.0.0.1:8000', changeOrigin: true };

export default defineConfig({
  plugins: [tailwindcss(), sveltekit()],
  server: { proxy: { '/display': backend, '/events': backend, '/viewers/': backend, '/proxy': backend, '/files/': backend } }
});
