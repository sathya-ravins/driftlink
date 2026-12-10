import adapter from "@sveltejs/adapter-static";
import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    sveltekit({
      // A static single-page app: S3 + CloudFront serve index.html for every
      // path, and the page calls the API from the browser.
      adapter: adapter({ fallback: "index.html" }),
    }),
  ],
  test: {
    include: ["src/**/*.test.ts"],
  },
});
