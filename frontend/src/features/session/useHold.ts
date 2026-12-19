import { useEffect, useRef, useState, type PointerEvent } from "react";

import { HoldDetector } from "./hold";

/** Long enough to be deliberate, short enough to stop quickly. */
const HOLD_MS = 1000;
/** A longer touch that is not a hold is cancelled, not taken as a tap. */
const TAP_MAX_MS = 400;
const TICK_MS = 30;

/**
 * Turns touches into "tap" and "hold". While the finger is down, `progress` goes from 0 to 1 for
 * the ring that fills. Keyboards and TalkBack's double tap give a click without a held finger:
 * they count as a tap.
 */
export function useHold(onTap: () => void, onHold: (() => void) | null) {
  const detector = useRef(new HoldDetector({ holdMs: HOLD_MS, tapMaxMs: TAP_MAX_MS }));
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const [progress, setProgress] = useState(0);
  const handlers = useRef({ onTap, onHold });
  useEffect(() => {
    handlers.current = { onTap, onHold };
  });

  const stopTicking = () => {
    if (timer.current !== null) {
      clearInterval(timer.current);
      timer.current = null;
    }
    setProgress(0);
  };

  useEffect(() => stopTicking, []);

  return {
    progress,
    holding: progress > 0,
    bind: {
      onPointerDown: (event: PointerEvent) => {
        event.preventDefault();
        const now = Date.now();
        detector.current.down(now);
        if (handlers.current.onHold === null) {
          return;
        }
        timer.current = setInterval(() => {
          const at = Date.now();
          setProgress(detector.current.progress(at));
          if (detector.current.tick(at) === "hold") {
            stopTicking();
            handlers.current.onHold?.();
          }
        }, TICK_MS);
      },
      onPointerUp: () => {
        const gesture = detector.current.up(Date.now());
        stopTicking();
        if (gesture === "tap") {
          handlers.current.onTap();
        }
      },
      onPointerCancel: () => {
        detector.current.up(Date.now());
        stopTicking();
      },
      onClick: (event: { detail: number }) => {
        // `detail` is 0 for a click that does not come from a pointer: keyboard, TalkBack.
        if (event.detail === 0) {
          handlers.current.onTap();
        }
      },
    },
  };
}
