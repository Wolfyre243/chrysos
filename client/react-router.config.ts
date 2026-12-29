import { join } from "node:path";

import type { Config } from "@react-router/dev/config";

export default {
  appDirectory: "src/app",
  ssr: false,
  // Runs last, once `index.html` exists, so the file list is complete.
  buildEnd: ({ reactRouterConfig }) =>
    writeServiceWorker(join(reactRouterConfig.buildDirectory, "client")),
} satisfies Config;

/** Writes `sw.js`, which serves the built files, and only those, offline. */
async function writeServiceWorker(directory: string) {
  // Imported here so the dev server doesn't load it.
  const { generateSW } = await import("workbox-build");
  const { count, warnings } = await generateSW({
    globDirectory: directory,
    globPatterns: ["**/*"],
    globIgnores: ["sw.js"],
    swDest: join(directory, "sw.js"),
    // Vite already puts a hash in these names.
    dontCacheBustURLsMatching: /^assets\//,
    // Every page is `index.html`, but `/api` always goes to the server.
    navigateFallback: "/index.html",
    navigateFallbackDenylist: [/^\/api(?:[/?]|$)/],
    // A new version waits until the user accepts it in `UpdatePrompt`.
    skipWaiting: false,
    clientsClaim: false,
    cleanupOutdatedCaches: true,
    inlineWorkboxRuntime: true,
    sourcemap: false,
  });
  // For example a file too big to cache, which would be missing offline.
  if (warnings.length > 0) throw new Error(warnings.join("\n"));
  console.log(`Service worker: ${count} files cached for offline use`);
}
