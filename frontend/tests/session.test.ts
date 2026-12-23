import { describe, expect, test } from "vitest";

import {
  initialState,
  reduce,
  type SessionEvent,
  type SessionState,
} from "../src/features/session/machine";

function play(...events: SessionEvent[]): SessionState {
  return events.reduce(reduce, initialState(true));
}

const STARTED: SessionEvent[] = [{ type: "start" }, { type: "cameraReady" }];
const ACTIVE: SessionEvent[] = [...STARTED, { type: "connected", distancesCalibrated: true }];

describe("a normal session", () => {
  test("start, camera, connection, active", () => {
    expect(play({ type: "start" }).kind).toBe("requestingCamera");
    expect(play(...STARTED).kind).toBe("connecting");
    expect(play(...ACTIVE)).toEqual({ kind: "active", hasToken: true, distancesCalibrated: true });
  });

  test("stopping returns to idle from any working state", () => {
    for (const before of [STARTED, ACTIVE, [...ACTIVE, { type: "silence" } as SessionEvent]]) {
      expect(play(...before, { type: "stop" }).kind).toBe("idle");
    }
  });

  test("the laptop says when distances cannot be trusted", () => {
    expect(play(...STARTED, { type: "connected", distancesCalibrated: false })).toMatchObject({
      distancesCalibrated: false,
    });
  });
});

describe("never fail silently", () => {
  test("silence from the laptop pauses the assistance, and it comes back", () => {
    const paused = play(...ACTIVE, { type: "silence" });
    expect(paused.kind).toBe("reconnecting");

    expect(reduce(paused, { type: "connected", distancesCalibrated: true }).kind).toBe("active");
  });

  test.each([
    [1006, "reconnecting"],
    [1001, "reconnecting"],
    [4408, "reconnecting"],
    [1011, "error"],
    [4401, "error"],
    [4409, "error"],
  ])("a connection closed with code %i leads to %s", (code, kind) => {
    expect(play(...ACTIVE, { type: "closed", code }).kind).toBe(kind);
  });

  test.each<[SessionEvent, string]>([
    [{ type: "cameraRefused" }, "cameraRefused"],
    [{ type: "cameraUnavailable" }, "unsupported"],
  ])("a camera problem gives a clear error", (event, reason) => {
    expect(play({ type: "start" }, event)).toMatchObject({ kind: "error", reason });
  });

  test.each([
    [4401, "badToken"],
    [4409, "busy"],
    [1011, "aiStopped"],
  ])("code %i gives the reason %s", (code, reason) => {
    expect(play(...STARTED, { type: "closed", code })).toMatchObject({ kind: "error", reason });
  });

  test("without a pairing code, starting explains what to do", () => {
    expect(reduce(initialState(false), { type: "start" })).toMatchObject({
      kind: "error",
      reason: "noToken",
    });
  });
});

test("a laptop that cannot be reached at the start is announced, not silent", () => {
  expect(play(...STARTED, { type: "closed", code: 1006 }).kind).toBe("reconnecting");
});

test("the phone knows if the laptop was never found, or was lost during the walk", () => {
  const closed: SessionEvent = { type: "closed", code: 1006 };

  expect(play(...STARTED, closed, closed)).toMatchObject({ laptopFound: false });
  expect(play(...STARTED, { type: "silence" })).toMatchObject({ laptopFound: false });
  expect(play(...ACTIVE, closed, closed)).toMatchObject({ laptopFound: true });
  expect(play(...ACTIVE, { type: "silence" })).toMatchObject({ laptopFound: true });
});

describe("no impossible state", () => {
  test("a connection cannot appear before the camera", () => {
    expect(play({ type: "connected", distancesCalibrated: true }).kind).toBe("idle");
  });

  test("silence means nothing when the assistance is not working", () => {
    expect(play({ type: "silence" }).kind).toBe("idle");
  });

  test("a retry after a refused camera asks for it again", () => {
    expect(play({ type: "start" }, { type: "cameraRefused" }, { type: "start" }).kind).toBe(
      "requestingCamera",
    );
  });

  test("a retry cannot help without a pairing code", () => {
    const state = reduce(reduce(initialState(false), { type: "start" }), { type: "start" });
    expect(state).toMatchObject({ kind: "error", reason: "noToken" });
  });
});
