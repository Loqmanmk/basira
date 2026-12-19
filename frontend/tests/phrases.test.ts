import { describe, expect, test } from "vitest";

import { phraseOf } from "../src/features/alerts/phrases";
import type { Alert } from "../src/services/protocol";

function alert(overrides: Partial<Alert>): Alert {
  return { object: "car", level: "warning", zone: "center", distanceM: 3, ...overrides };
}

describe("phrases: what, then where, then how far", () => {
  test.each<[Partial<Alert>, string]>([
    [
      { object: "car", level: "urgent", zone: "left", distanceM: 4.2 },
      "Voiture à gauche, 4 mètres",
    ],
    [{ object: "pole", level: "urgent", zone: "center", distanceM: 1.2 }, "Stop. Poteau devant"],
    [
      { object: "stairs", level: "warning", zone: "center", distanceM: 3 },
      "Escalier devant, 3 mètres",
    ],
    [
      { object: "crosswalk", level: "information", zone: "center", distanceM: 4 },
      "Passage piéton devant",
    ],
    [
      { object: "person", level: "warning", zone: "center", distanceM: 1.4 },
      "Personne devant, 1 mètre",
    ],
    [{ object: "pole", level: "warning", zone: "center", distanceM: null }, "Poteau devant"],
    [
      { object: "stop_sign", level: "information", zone: "right", distanceM: 4 },
      "Panneau stop à droite",
    ],
  ])("%o", (overrides, phrase) => {
    expect(phraseOf(alert(overrides), { withDistance: true })).toBe(phrase);
  });

  test("no number is spoken when the distance cannot be trusted", () => {
    expect(
      phraseOf(alert({ level: "urgent", zone: "left", distanceM: 4.2 }), { withDistance: false }),
    ).toBe("Voiture à gauche");
  });

  test("never promises that the way is safe", () => {
    const objects = [
      "person",
      "bicycle",
      "car",
      "motorcycle",
      "bus",
      "truck",
      "stop_sign",
      "crosswalk",
      "stairs",
      "pole",
    ] as const;
    const levels = ["information", "warning", "urgent"] as const;
    for (const object of objects) {
      for (const level of levels) {
        const phrase = phraseOf(alert({ object, level }), { withDistance: true }).toLowerCase();
        expect(phrase).not.toMatch(/pouvez|traverser|sûr|libre/);
      }
    }
  });
});
