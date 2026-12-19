/** Checks the phone makes by itself: is the camera seeing anything, and where does it look. */

export type Light = "ok" | "dark" | "covered";

/** Starting values, to tune with the real phone in phase 8. Brightness goes from 0 to 255. */
const COVERED_MAX_MEAN = 12;
const COVERED_MAX_SPREAD = 6;
const DARK_MAX_MEAN = 45;
const RADIANS_TO_DEGREES = 180 / Math.PI;
const NO_GRAVITY = 1e-6;

/** `rgba` holds red, green, blue, alpha for each point, as a canvas gives them. */
export function lightOf(rgba: Uint8ClampedArray): Light {
  const count = rgba.length / 4;
  if (count === 0) {
    return "covered";
  }
  let sum = 0;
  let sumOfSquares = 0;
  for (let index = 0; index < rgba.length; index += 4) {
    const gray = ((rgba[index] ?? 0) + (rgba[index + 1] ?? 0) + (rgba[index + 2] ?? 0)) / 3;
    sum += gray;
    sumOfSquares += gray * gray;
  }
  const mean = sum / count;
  const spread = Math.sqrt(Math.max(sumOfSquares / count - mean * mean, 0));
  // A lens covered by a finger or a pocket is dark and almost uniform.
  if (mean <= COVERED_MAX_MEAN && spread <= COVERED_MAX_SPREAD) {
    return "covered";
  }
  return mean <= DARK_MAX_MEAN ? "dark" : "ok";
}

/**
 * How far below the horizon the back camera looks, in degrees, from the gravity the phone feels
 * (`DeviceMotionEvent.accelerationIncludingGravity`). It does not depend on portrait or landscape.
 */
export function cameraDownAngleDeg(gravity: {
  readonly x: number;
  readonly y: number;
  readonly z: number;
}): number | null {
  const length = Math.hypot(gravity.x, gravity.y, gravity.z);
  if (length < NO_GRAVITY) {
    return null;
  }
  // The back camera looks along -z. Gravity pulls opposite to the measured vector.
  const downAlongCamera = gravity.z / length;
  return Math.asin(Math.min(Math.max(downAlongCamera, -1), 1)) * RADIANS_TO_DEGREES;
}

/** Says a problem once it has lasted, then again only if it keeps going. */
export class ConditionReporter {
  private since: number | null = null;
  private saidAt: number | null = null;

  constructor(
    private readonly options: { readonly confirmMs: number; readonly repeatMs: number },
  ) {}

  /** Returns true when the problem must be said now. */
  update(present: boolean, now: number): boolean {
    if (!present) {
      this.since = null;
      this.saidAt = null;
      return false;
    }
    this.since ??= now;
    if (now - this.since < this.options.confirmMs) {
      return false;
    }
    if (this.saidAt === null || now - this.saidAt >= this.options.repeatMs) {
      this.saidAt = now;
      return true;
    }
    return false;
  }
}
