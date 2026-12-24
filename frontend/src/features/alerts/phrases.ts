import { meters, near, objectNames, places, spoken } from "../../i18n/fr";
import type { Alert, DistanceWords, Nearby, ObjectName } from "../../services/protocol";

/** Useful to know, but not in the way: a number would only make the phrase longer. */
const LANDMARKS: ReadonlySet<ObjectName> = new Set<ObjectName>(["crosswalk", "stop_sign"]);
/** The same as "near" in docs/PLAN.md. */
const NEAR_M = 2;

/**
 * What, then where, then how far. The same rules as the subtitles of the laptop
 * (backend/src/basira/infrastructure/video/phrases.py).
 */
export function phraseOf(alert: Alert, words: DistanceWords): string {
  if (alert.level === "urgent" && alert.zone === "center") {
    // The order to stop comes first, and a number would only delay it.
    return `Stop. ${objectNames[alert.object]} ${places[alert.zone]}`;
  }
  return describe(alert, words);
}

/** The answer to "what is around me?". It never says that the way is free: Basira misses things. */
export function describeAround(around: readonly Nearby[], words: DistanceWords): string {
  if (around.length === 0) {
    return spoken.nothingDetected;
  }
  return around.map((nearby) => `${describe(nearby, words)}.`).join(" ");
}

function describe(nearby: Nearby, words: DistanceWords): string {
  const phrase = `${objectNames[nearby.object]} ${places[nearby.zone]}`;
  if (LANDMARKS.has(nearby.object) || nearby.distanceM === null || words === "none") {
    return phrase;
  }
  if (words === "near") {
    return nearby.distanceM <= NEAR_M ? `${phrase}, ${near}` : phrase;
  }
  return `${phrase}, ${meters(Math.max(Math.round(nearby.distanceM), 1))}`;
}
