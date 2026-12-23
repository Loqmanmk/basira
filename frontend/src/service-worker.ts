/** Runs beside the page, in the browser of the phone. The logic is in offline/shell.ts. */
import { answer, keepShell, type ShellCache, type ShellDeps } from "./offline/shell";

const CACHE = "basira-shell";
/** Longer than a slow Wi-Fi answer, short enough for a person who waits for a voice. */
const WAIT_MS = 3000;

/** The few parts of a service worker used here: the page types of TypeScript do not have them. */
interface WorkerEvent extends Event {
  waitUntil(work: Promise<unknown>): void;
}
interface FetchEvent extends WorkerEvent {
  readonly request: Request;
  respondWith(response: Promise<Response>): void;
}
interface WorkerScope {
  readonly location: { readonly origin: string };
  readonly clients: { claim(): Promise<void> };
  skipWaiting(): Promise<void>;
  addEventListener(type: "install" | "activate", listener: (event: WorkerEvent) => void): void;
  addEventListener(type: "fetch", listener: (event: FetchEvent) => void): void;
}

const worker = self as unknown as WorkerScope;

const cache: ShellCache = {
  match: async (key) => (await caches.open(CACHE)).match(key),
  put: async (key, response) => (await caches.open(CACHE)).put(key, response),
  clear: async () => {
    await caches.delete(CACHE);
  },
};
const deps: ShellDeps = {
  origin: worker.location.origin,
  cache,
  fetch: (address) => fetch(address),
  waitMs: WAIT_MS,
};

worker.addEventListener("install", (event) => {
  event.waitUntil(keepShell(deps).then(() => worker.skipWaiting()));
});

worker.addEventListener("activate", (event) => {
  event.waitUntil(worker.clients.claim());
});

worker.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method === "GET" && new URL(request.url).origin === worker.location.origin) {
    event.respondWith(answer(request.url, deps));
  }
});
