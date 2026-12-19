/**
 * Short sounds and vibrations: faster than words, and understood in any language.
 * Android allows both only after a touch, so `unlock` is called from the first one.
 */
import type { Alert, Zone } from "../../services/protocol";
import type { FeedbackPort } from "../session/assistant";

type Cue = "start" | "stop" | "lost" | "back";

/** Frequencies in hertz and lengths in milliseconds of each sound. */
const CUES: Record<Cue, readonly (readonly [number, number])[]> = {
  start: [
    [523, 120],
    [784, 160],
  ],
  back: [
    [523, 120],
    [784, 160],
  ],
  stop: [
    [784, 120],
    [523, 160],
  ],
  lost: [
    [220, 150],
    [220, 150],
  ],
};

const VIBRATIONS = {
  urgent: [200, 100, 200],
  warning: [80],
  start: [40],
  stop: [40],
  lost: [600],
} as const;

const URGENT_TONE_HZ = 1046;
const URGENT_TONE_MS = 120;
const GAP_MS = 40;
const VOLUME = 0.25;
const MS_PER_S = 1000;

/** With stereo headphones, the urgent tone comes from the side of the danger. */
const PAN: Record<Zone, number> = { left: -1, center: 0, right: 1 };

export class BrowserFeedback implements FeedbackPort {
  private audio: AudioContext | null = null;

  constructor(private readonly vibrationOn: () => boolean) {}

  /** Call from a touch: browsers only allow sound and vibration after one. */
  unlock(): void {
    this.audio ??= new AudioContext();
    void this.audio.resume();
  }

  cue(kind: Cue): void {
    this.play(CUES[kind], 0);
    if (kind !== "back") {
      this.vibrate(VIBRATIONS[kind]);
    }
  }

  alert(alert: Alert): void {
    if (alert.level === "urgent") {
      this.play([[URGENT_TONE_HZ, URGENT_TONE_MS]], PAN[alert.zone]);
      this.vibrate(VIBRATIONS.urgent);
    } else if (alert.level === "warning") {
      this.vibrate(VIBRATIONS.warning);
    }
  }

  private play(notes: readonly (readonly [number, number])[], pan: number): void {
    const audio = this.audio;
    if (audio === null) {
      return;
    }
    let at = audio.currentTime;
    for (const [frequency, lengthMs] of notes) {
      const oscillator = audio.createOscillator();
      const gain = audio.createGain();
      const panner = audio.createStereoPanner();
      oscillator.frequency.value = frequency;
      panner.pan.value = pan;
      const length = lengthMs / MS_PER_S;
      // A short fade in and out, so the sound is soft and never clicks.
      gain.gain.setValueAtTime(0, at);
      gain.gain.linearRampToValueAtTime(VOLUME, at + 0.01);
      gain.gain.linearRampToValueAtTime(0, at + length);
      oscillator.connect(gain).connect(panner).connect(audio.destination);
      oscillator.start(at);
      oscillator.stop(at + length);
      at += length + GAP_MS / MS_PER_S;
    }
  }

  private vibrate(pattern: readonly number[]): void {
    if (this.vibrationOn() && "vibrate" in navigator) {
      navigator.vibrate([...pattern]);
    }
  }
}
