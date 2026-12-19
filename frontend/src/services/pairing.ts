/**
 * The laptop shows the address `https://<laptop>/#token=<code>`. Browsers never send the part
 * after `#` to a server, so the code stays out of every log. The app reads it, then removes it
 * from the address bar at once, so it does not stay in the browser history.
 */

/** The laptop makes the code with `secrets.token_urlsafe(32)`: 43 characters of this alphabet. */
const CODE = /^#token=([A-Za-z0-9_-]{32,128})$/;

export function readPairingCode(
  location: { readonly hash: string; readonly pathname: string; readonly search: string },
  history: { replaceState(data: null, unused: string, url: string): void },
): string | null {
  const match = CODE.exec(location.hash);
  if (location.hash !== "") {
    history.replaceState(null, "", `${location.pathname}${location.search}`);
  }
  return match?.[1] ?? null;
}

/** The socket comes from the same laptop as the page: a secure page gets a secure socket. */
export function socketAddress(location: {
  readonly protocol: string;
  readonly host: string;
}): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/ws`;
}
