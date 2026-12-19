import type { Speaker } from "./voiceQueue";

export const VOICE_RATES = { slow: 0.8, normal: 1, fast: 1.3 } as const;

/** The phone's own French voice, through the Web Speech API. */
export class WebSpeechSpeaker implements Speaker {
  /** Kept alive on purpose: Chrome can lose the end of a phrase whose object was collected. */
  private utterance: SpeechSynthesisUtterance | null = null;

  constructor(
    private readonly synth: SpeechSynthesis,
    private rate: number,
  ) {}

  setRate(rate: number): void {
    this.rate = rate;
  }

  speak(text: string, onEnd: () => void): void {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "fr-FR";
    utterance.rate = this.rate;
    const french = this.synth.getVoices().find((voice) => voice.lang.startsWith("fr"));
    if (french !== undefined) {
      utterance.voice = french;
    }
    // An interrupted or failed phrase also ends: the queue must never wait for ever.
    utterance.onend = onEnd;
    utterance.onerror = onEnd;
    this.utterance = utterance;
    this.synth.speak(utterance);
  }

  cancel(): void {
    if (this.utterance !== null) {
      // The queue already moved on: the end of the cut phrase must not be reported.
      this.utterance.onend = null;
      this.utterance.onerror = null;
      this.utterance = null;
    }
    this.synth.cancel();
  }
}
