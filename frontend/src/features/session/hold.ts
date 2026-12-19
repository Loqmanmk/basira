/**
 * One touch starts; a finger held for a moment stops. A touch from a pocket or a sleeve must never
 * switch off the protection without the person knowing.
 */

export type Gesture = "tap" | "hold" | "cancelled";

export class HoldDetector {
  private downAt: number | null = null;
  private held = false;

  constructor(private readonly options: { readonly holdMs: number; readonly tapMaxMs: number }) {}

  down(now: number): void {
    this.downAt = now;
    this.held = false;
  }

  /** Call often while the finger is down. Returns "hold" once, when the time is reached. */
  tick(now: number): Gesture | null {
    if (this.downAt === null || this.held || now - this.downAt < this.options.holdMs) {
      return null;
    }
    this.held = true;
    return "hold";
  }

  up(now: number): Gesture | null {
    const downAt = this.downAt;
    this.downAt = null;
    if (downAt === null || this.held) {
      return null;
    }
    return now - downAt <= this.options.tapMaxMs ? "tap" : "cancelled";
  }

  /** From 0 to 1, for the ring that fills while the finger is held. */
  progress(now: number): number {
    if (this.downAt === null) {
      return 0;
    }
    return Math.min((now - this.downAt) / this.options.holdMs, 1);
  }
}
