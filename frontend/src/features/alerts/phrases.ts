import { meters, objectNames, places } from "../../i18n/fr";
import type { Alert } from "../../services/protocol";

/**
 * What, then where, then how far. The same rules as the subtitles of the laptop
 * (backend/src/basira/infrastructure/video/phrases.py).
 */
export function phraseOf(alert: Alert, options: { readonly withDistance: boolean }): string {
  const phrase = `${objectNames[alert.object]} ${places[alert.zone]}`;
  if (alert.level === "urgent" && alert.zone === "center") {
    // The order to stop comes first, and a number would only delay it.
    return `Stop. ${phrase}`;
  }
  if (alert.level === "information" || alert.distanceM === null || !options.withDistance) {
    return phrase;
  }
  return `${phrase}, ${meters(Math.max(Math.round(alert.distanceM), 1))}`;
}
