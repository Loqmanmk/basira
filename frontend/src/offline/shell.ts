/**
 * Keeps a copy of the app on the phone, so it opens and speaks even when the laptop is off.
 * Without it, the person would touch the icon and get a silent error page of the browser.
 * Only the files of the app are kept: never an image of the camera, never the pairing code.
 */

export interface ShellCache {
  match(key: string): Promise<Response | undefined>;
  put(key: string, response: Response): Promise<void>;
  clear(): Promise<void>;
}

export interface ShellDeps {
  readonly origin: string;
  readonly cache: ShellCache;
  readonly fetch: (address: string) => Promise<Response>;
  /** How long the laptop may take before the kept copy is shown. */
  readonly waitMs: number;
}

const PAGE = "/";
const FILES_OF_PAGE = /(?:src|href)="(\/[^"]+)"/g;

/** Called when the app is opened for the first time. */
export async function keepShell(deps: ShellDeps): Promise<void> {
  const page = await fromLaptop(PAGE, deps);
  const files = [...(await page.text()).matchAll(FILES_OF_PAGE)].map((match) => match[1] ?? PAGE);
  await Promise.all(files.map((file) => fromLaptop(file, deps)));
}

/** The laptop first, so the app is never older than the laptop when both are there. */
export async function answer(address: string, deps: ShellDeps): Promise<Response> {
  // Only the path: the part after `#` can hold the pairing code, and must not be written.
  const path = new URL(address).pathname;
  const laptop = fromLaptop(path, deps);
  const quick = await Promise.race([laptop.catch(() => null), nothingAfter(deps.waitMs)]);
  if (quick !== null) {
    return quick;
  }
  return (await deps.cache.match(path)) ?? laptop;
}

async function fromLaptop(path: string, deps: ShellDeps): Promise<Response> {
  const response = await deps.fetch(deps.origin + path);
  if (!response.ok) {
    return response;
  }
  if (path === PAGE) {
    const kept = await deps.cache.match(PAGE);
    if (kept !== undefined && (await kept.text()) !== (await response.clone().text())) {
      // Another version of the app: its files have other names, so the old ones are useless.
      await deps.cache.clear();
    }
  }
  await deps.cache.put(path, response.clone());
  return response;
}

function nothingAfter(ms: number): Promise<null> {
  return new Promise((resolve) => {
    setTimeout(() => {
      resolve(null);
    }, ms);
  });
}
