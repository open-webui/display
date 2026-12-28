import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

export default {
  preprocess: vitePreprocess(),
  kit: {
    adapter: adapter({ pages: 'oportal/build' }),
    prerender: {
      handleHttpError({ status, path, message }) {
        // FastAPI serves the viewer manifest at runtime.
        if (status === 404 && path === '/manifest.webmanifest') return;
        throw new Error(message);
      }
    }
  }
};
