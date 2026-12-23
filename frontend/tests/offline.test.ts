import { describe, expect, test } from "vitest";

import { answer, keepShell, type ShellCache } from "../src/offline/shell";

const ORIGIN = "https://192.168.1.20:8443";
const PAGE = '<link href="/assets/a.css"><script src="/assets/a.js"></script>';

class MapCache implements ShellCache {
  files = new Map<string, Response>();
  match(key: string) {
    return Promise.resolve(this.files.get(key)?.clone());
  }
  put(key: string, response: Response) {
    this.files.set(key, response);
    return Promise.resolve();
  }
  clear() {
    this.files.clear();
    return Promise.resolve();
  }
}

function laptop(pages: Record<string, string>) {
  return {
    on: true,
    fetch(address: string): Promise<Response> {
      if (!this.on) return Promise.reject(new TypeError("unreachable"));
      const text = pages[new URL(address).pathname];
      return Promise.resolve(new Response(text ?? "", { status: text === undefined ? 404 : 200 }));
    },
  };
}

function world(pages: Record<string, string>) {
  const cache = new MapCache();
  const server = laptop(pages);
  const deps = {
    origin: ORIGIN,
    cache,
    fetch: (address: string) => server.fetch(address),
    waitMs: 20,
  };
  return { cache, server, deps };
}

describe("the app opens even when the laptop is off", () => {
  test("the page and its files are kept at the installation", async () => {
    const { cache, server, deps } = world({
      "/": PAGE,
      "/assets/a.css": "css",
      "/assets/a.js": "js",
    });

    await keepShell(deps);
    server.on = false;

    expect([...cache.files.keys()].sort()).toEqual(["/", "/assets/a.css", "/assets/a.js"]);
    expect(await (await answer(`${ORIGIN}/`, deps)).text()).toBe(PAGE);
    expect(await (await answer(`${ORIGIN}/assets/a.js`, deps)).text()).toBe("js");
  });

  test("a laptop that never answers does not block the app", async () => {
    const { deps } = world({ "/": PAGE });
    await answer(`${ORIGIN}/`, deps);

    const silent = { ...deps, fetch: () => new Promise<Response>(() => undefined) };

    expect(await (await answer(`${ORIGIN}/`, silent)).text()).toBe(PAGE);
  });

  test("a slow laptop is still awaited when nothing was kept", async () => {
    const { deps } = world({});
    const slow = {
      ...deps,
      fetch: () =>
        new Promise<Response>((resolve) => {
          setTimeout(() => {
            resolve(new Response("late"));
          }, 60);
        }),
    };

    expect(await (await answer(`${ORIGIN}/`, slow)).text()).toBe("late");
  });
});

describe("the newest app wins", () => {
  test("the laptop is asked first, and an old version is thrown away", async () => {
    const pages: Record<string, string> = {
      "/": PAGE,
      "/assets/a.js": "js",
      "/assets/a.css": "css",
    };
    const { cache, deps } = world(pages);
    await keepShell(deps);

    pages["/"] = '<script src="/assets/b.js"></script>';
    const shown = await answer(`${ORIGIN}/`, deps);

    expect(await shown.text()).toContain("b.js");
    expect([...cache.files.keys()]).toEqual(["/"]);
  });

  test("an error page is never kept", async () => {
    const { cache, deps } = world({});

    expect((await answer(`${ORIGIN}/missing.js`, deps)).status).toBe(404);
    expect(cache.files.size).toBe(0);
  });
});

test("the pairing code is never written in the kept files", async () => {
  const { cache, deps } = world({ "/": PAGE });

  await answer(`${ORIGIN}/#token=${"A".repeat(43)}`, deps);

  expect([...cache.files.keys()]).toEqual(["/"]);
});
