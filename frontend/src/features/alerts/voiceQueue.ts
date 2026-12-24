/**
 * Decides what the voice says, and when. The phone speaks one phrase at a time:
 * - "interrupt": urgent alerts and states. Stops the current phrase, speaks at once.
 * - "wait": warnings. Waits for the end of the current phrase; only the newest one waits.
 * - "ifFree": information. Waits too, but never takes the place of a warning that waits.
 */

export type Urgency = "interrupt" | "wait" | "ifFree";

export interface Speaker {
  speak(text: string, onEnd: () => void): void;
  cancel(): void;
}

interface Waiting {
  readonly text: string;
  readonly since: number;
}

export class VoiceQueue {
  private speaking = false;
  private waiting: Waiting | null = null;
  /** Each phrase gets a number, so a late "end" of a cancelled phrase is ignored. */
  private current = 0;

  constructor(
    private readonly speaker: Speaker,
    private readonly now: () => number,
    private readonly options: { readonly maxWaitMs: number },
  ) {}

  say(text: string, urgency: Urgency): void {
    if (urgency === "interrupt") {
      this.waiting = null;
      if (this.speaking) {
        this.speaker.cancel();
      }
      this.start(text);
      return;
    }
    if (!this.speaking) {
      this.start(text);
      return;
    }
    if (urgency === "wait" || this.waiting === null) {
      this.waiting = { text, since: this.now() };
    }
  }

  /** Stop speaking at once, and forget what was waiting. */
  silence(): void {
    this.waiting = null;
    if (this.speaking) {
      this.speaking = false;
      this.current += 1;
      this.speaker.cancel();
    }
  }

  private start(text: string): void {
    this.speaking = true;
    this.current += 1;
    const phrase = this.current;
    this.speaker.speak(text, () => {
      if (phrase === this.current) {
        this.ended();
      }
    });
  }

  private ended(): void {
    this.speaking = false;
    const next = this.waiting;
    this.waiting = null;
    // A phrase that waited too long describes the past.
    if (next !== null && this.now() - next.since <= this.options.maxWaitMs) {
      this.start(next.text);
    }
  }
}
