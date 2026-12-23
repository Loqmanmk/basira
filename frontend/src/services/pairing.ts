/**
 * The laptop shows the address `https://<laptop>/#token=<code>`. Browsers never send the part
 * after `#` to a server, so the code stays out of every log. The app reads it, then removes it
 * from the address bar at once, so it does not stay in the browser history.
 *
 * The phone keeps the code, so it is scanned only once. `basira forget-phone` cancels it.
 */

/** The laptop makes the code with `secrets.token_urlsafe(32)`: 43 characters of this alphabet. */
const CODE = /^[A-Za-z0-9_-]{32,128}$/;
const PREFIX = "#token=";
const KEY = "basira.pairing";

export function readPairingCode(
  location: { readonly hash: string; readonly pathname: string; readonly search: string },
  history: { replaceState(data: null, unused: string, url: string): void },
): string | null {
  // Read before the address is cleaned: `location` changes at once.
  const { hash } = location;
  if (hash !== "") {
    history.replaceState(null, "", `${location.pathname}${location.search}`);
  }
  return hash.startsWith(PREFIX) ? valid(hash.slice(PREFIX.length)) : null;
}

/** A code just scanned replaces the kept one. Without a scan, the kept one is used. */
export function rememberCode(
  store: { getItem(key: string): string | null; setItem(key: string, value: string): void },
  scanned: string | null,
): string | null {
  if (scanned === null) {
    return valid(store.getItem(KEY));
  }
  store.setItem(KEY, scanned);
  return scanned;
}

function valid(code: string | null): string | null {
  return code !== null && CODE.test(code) ? code : null;
}

/** The socket comes from the same laptop as the page: a secure page gets a secure socket. */
export function socketAddress(location: {
  readonly protocol: string;
  readonly host: string;
}): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/ws`;
}
