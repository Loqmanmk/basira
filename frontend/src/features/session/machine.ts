/**
 * The states of a phone session. Only the moves listed here are possible, so the app can never
 * speak alerts while it is not working, or stay silent while it believes it is.
 */
import type { DistanceWords } from "../../services/protocol";

export type ErrorReason =
  "cameraRefused" | "noToken" | "badToken" | "busy" | "aiStopped" | "unsupported";

export type SessionState =
  | { readonly kind: "idle"; readonly hasToken: boolean }
  | { readonly kind: "requestingCamera"; readonly hasToken: boolean }
  | { readonly kind: "connecting"; readonly hasToken: boolean }
  | { readonly kind: "active"; readonly hasToken: boolean; readonly distances: DistanceWords }
  | {
      readonly kind: "reconnecting";
      readonly hasToken: boolean;
      /** False when the laptop never answered since the start: it is probably off. */
      readonly laptopFound: boolean;
    }
  | { readonly kind: "error"; readonly hasToken: boolean; readonly reason: ErrorReason };

export type SessionEvent =
  | { readonly type: "start" }
  | { readonly type: "stop" }
  | { readonly type: "cameraReady" }
  | { readonly type: "cameraRefused" }
  | { readonly type: "cameraUnavailable" }
  | { readonly type: "connected"; readonly distances: DistanceWords }
  /** No message from the laptop for too long. */
  | { readonly type: "silence" }
  | { readonly type: "closed"; readonly code: number };

/** These close codes need a person: retrying alone would not help. Others are retried. */
const FINAL_CLOSE_CODES: Readonly<Record<number, ErrorReason>> = {
  1011: "aiStopped",
  4401: "badToken",
  4409: "busy",
};

/** Errors that a retry cannot fix. */
const NOT_RETRYABLE: ReadonlySet<ErrorReason> = new Set(["noToken", "unsupported"]);

export function initialState(hasToken: boolean): SessionState {
  return { kind: "idle", hasToken };
}

export function reduce(state: SessionState, event: SessionEvent): SessionState {
  const { hasToken } = state;
  if (event.type === "stop") {
    return { kind: "idle", hasToken };
  }
  switch (state.kind) {
    case "idle":
      return event.type === "start" ? startOrExplain(hasToken) : state;
    case "error":
      return event.type === "start" && !NOT_RETRYABLE.has(state.reason)
        ? startOrExplain(hasToken)
        : state;
    case "requestingCamera":
      if (event.type === "cameraReady") return { kind: "connecting", hasToken };
      if (event.type === "cameraRefused")
        return { kind: "error", hasToken, reason: "cameraRefused" };
      if (event.type === "cameraUnavailable")
        return { kind: "error", hasToken, reason: "unsupported" };
      return state;
    case "connecting":
    case "reconnecting":
      if (event.type === "silence") return paused(state);
      if (event.type === "connected") {
        return { kind: "active", hasToken, distances: event.distances };
      }
      return event.type === "closed" ? afterClose(state, event.code) : state;
    case "active":
      if (event.type === "silence") return paused(state);
      return event.type === "closed" ? afterClose(state, event.code) : state;
  }
}

function startOrExplain(hasToken: boolean): SessionState {
  return hasToken
    ? { kind: "requestingCamera", hasToken }
    : { kind: "error", hasToken, reason: "noToken" };
}

function afterClose(state: SessionState, code: number): SessionState {
  const reason = FINAL_CLOSE_CODES[code];
  if (reason !== undefined) {
    return { kind: "error", hasToken: state.hasToken, reason };
  }
  // A lost network, a silent phone or a stopping server: try again, and say so, even at the start.
  return paused(state);
}

function paused(state: SessionState): SessionState {
  const laptopFound =
    state.kind === "active" || (state.kind === "reconnecting" && state.laptopFound);
  return { kind: "reconnecting", hasToken: state.hasToken, laptopFound };
}
