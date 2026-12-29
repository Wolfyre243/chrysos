import { useCallback, useEffect, useState } from "react";

const CHECK_INTERVAL = 60 * 60 * 1000;

/**
 * Registers the service worker and says when a new version is ready. The page
 * keeps running the old version until `reload` is called.
 */
export function useAppUpdate() {
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    // Only a production build has a service worker, and browsers allow one
    // only over HTTPS or on localhost.
    if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;

    const controller = new AbortController();
    void watchForUpdates(() => setIsReady(true), controller.signal);
    return () => controller.abort();
  }, []);

  const dismiss = useCallback(() => setIsReady(false), []);

  return { isReady, dismiss, reload };
}

async function watchForUpdates(onReady: () => void, signal: AbortSignal) {
  const { serviceWorker } = navigator;
  let registration: ServiceWorkerRegistration;
  try {
    registration = await serviceWorker.register("/sw.js");
  } catch (error) {
    // The app works without it, just not offline.
    console.error("Could not register the service worker", error);
    return;
  }
  if (signal.aborted) return;

  // On the first visit nothing is active yet, so there is nothing to update.
  const notifyIfWaiting = () => {
    if (registration.waiting && registration.active) onReady();
  };
  const watchInstalling = () =>
    registration.installing?.addEventListener("statechange", notifyIfWaiting, {
      signal,
    });
  notifyIfWaiting();
  watchInstalling();
  registration.addEventListener("updatefound", watchInstalling, { signal });

  // Another tab accepted the new version, so this one now runs an old one.
  serviceWorker.addEventListener("controllerchange", onReady, { signal });

  // Browsers look for a new version on navigation, which an installed app that
  // stays open may not do for days. Offline, the check fails and is skipped.
  const check = () => {
    if (document.visibilityState === "visible") {
      registration.update().catch(() => {});
    }
  };
  document.addEventListener("visibilitychange", check, { signal });
  const interval = setInterval(check, CHECK_INTERVAL);
  signal.addEventListener("abort", () => clearInterval(interval));
}

async function reload() {
  const registration = await navigator.serviceWorker.getRegistration();
  const waiting = registration?.waiting;
  if (!waiting) {
    // Another tab already switched to the new version.
    window.location.reload();
    return;
  }
  waiting.addEventListener("statechange", () => {
    if (waiting.state === "activated") window.location.reload();
  });
  waiting.postMessage({ type: "SKIP_WAITING" });
}
