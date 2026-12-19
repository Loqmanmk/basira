import { describe, expect, test } from "vitest";

import {
  ConditionReporter,
  cameraDownAngleDeg,
  lightOf,
  type Light,
} from "../src/features/camera/checks";

function pixels(values: number[]): Uint8ClampedArray {
  // RGBA, the same gray value in R, G and B.
  return new Uint8ClampedArray(values.flatMap((value) => [value, value, value, 255]));
}

describe("is the camera seeing anything", () => {
  test.each<[string, number[], Light]>([
    ["a normal street", [30, 90, 150, 210, 120, 60], "ok"],
    ["a dark evening", [20, 30, 40, 35, 25, 45], "dark"],
    ["a finger on the lens", [3, 4, 3, 5, 4, 3], "covered"],
  ])("%s", (_, values, light) => {
    expect(lightOf(pixels(values))).toBe(light);
  });
});

describe("where does the camera look", () => {
  test("upright phone: the camera looks straight ahead", () => {
    expect(cameraDownAngleDeg({ x: 0, y: 9.81, z: 0 })).toBeCloseTo(0);
  });

  test("phone lying flat, screen up: the camera looks at the ground", () => {
    expect(cameraDownAngleDeg({ x: 0, y: 0, z: 9.81 })).toBeCloseTo(90);
  });

  test("the angle does not depend on portrait or landscape", () => {
    const tilted = 9.81 * Math.sin(Math.PI / 4);
    expect(cameraDownAngleDeg({ x: tilted, y: 0, z: tilted })).toBeCloseTo(45);
    expect(cameraDownAngleDeg({ x: 0, y: tilted, z: tilted })).toBeCloseTo(45);
  });

  test("no reading gives no angle", () => {
    expect(cameraDownAngleDeg({ x: 0, y: 0, z: 0 })).toBeNull();
  });
});

describe("a problem is said once, then again only if it lasts", () => {
  function reporter() {
    return new ConditionReporter({ confirmMs: 2000, repeatMs: 30_000 });
  }

  test("a short problem is not said", () => {
    const report = reporter();
    expect(report.update(true, 0)).toBe(false);
    expect(report.update(true, 1500)).toBe(false);
    expect(report.update(false, 1600)).toBe(false);
    expect(report.update(true, 1700)).toBe(false);
  });

  test("a lasting problem is said once, then after 30 seconds", () => {
    const report = reporter();
    report.update(true, 0);

    expect(report.update(true, 2000)).toBe(true);
    expect(report.update(true, 10_000)).toBe(false);
    expect(report.update(true, 32_000)).toBe(true);
  });

  test("after the problem ends, a new one is said again", () => {
    const report = reporter();
    report.update(true, 0);
    report.update(true, 2000);
    report.update(false, 3000);
    report.update(true, 4000);

    expect(report.update(true, 6000)).toBe(true);
  });
});
