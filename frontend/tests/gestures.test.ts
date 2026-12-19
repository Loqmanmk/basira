import { describe, expect, test } from "vitest";

import { HoldDetector } from "../src/features/session/hold";

function detector() {
  return new HoldDetector({ holdMs: 1000, tapMaxMs: 400 });
}

describe("one touch starts, a held finger stops", () => {
  test("a short touch is a tap", () => {
    const hold = detector();
    hold.down(0);

    expect(hold.up(150)).toBe("tap");
  });

  test("a finger held for one second is a hold, reported once", () => {
    const hold = detector();
    hold.down(0);

    expect(hold.tick(500)).toBeNull();
    expect(hold.tick(1000)).toBe("hold");
    expect(hold.tick(1200)).toBeNull();
    expect(hold.up(1300)).toBeNull();
  });

  test("lifting the finger before one second cancels: a pocket never stops the assistance", () => {
    const hold = detector();
    hold.down(0);
    hold.tick(700);

    expect(hold.up(700)).toBe("cancelled");
  });

  test("the progress of the ring goes from 0 to 1", () => {
    const hold = detector();
    expect(hold.progress(0)).toBe(0);
    hold.down(100);

    expect(hold.progress(600)).toBeCloseTo(0.5);
    expect(hold.progress(5000)).toBe(1);
  });

  test("a release without a touch means nothing", () => {
    expect(detector().up(10)).toBeNull();
  });
});
