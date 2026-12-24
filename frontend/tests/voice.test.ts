import { describe, expect, test } from "vitest";

import { VoiceQueue, type Speaker } from "../src/features/alerts/voiceQueue";

class FakeSpeaker implements Speaker {
  spoken: string[] = [];
  cancelled = 0;
  private finish: (() => void) | null = null;

  speak(text: string, onEnd: () => void): void {
    this.spoken.push(text);
    this.finish = onEnd;
  }

  cancel(): void {
    this.cancelled += 1;
    this.finish = null;
  }

  endCurrent(): void {
    const finish = this.finish;
    this.finish = null;
    finish?.();
  }
}

function setup() {
  const speaker = new FakeSpeaker();
  let now = 0;
  const queue = new VoiceQueue(speaker, () => now, { maxWaitMs: 2000 });
  return {
    speaker,
    queue,
    at: (ms: number) => {
      now = ms;
    },
  };
}

describe("the voice says one thing at a time, the most important first", () => {
  test("an urgent alert interrupts the current phrase", () => {
    const { speaker, queue } = setup();
    queue.say("Escalier devant", "wait");

    queue.say("Stop. Voiture devant", "interrupt");

    expect(speaker.cancelled).toBe(1);
    expect(speaker.spoken).toEqual(["Escalier devant", "Stop. Voiture devant"]);
  });

  test("a warning waits for the end of the current phrase", () => {
    const { speaker, queue } = setup();
    queue.say("Stop. Voiture devant", "interrupt");
    queue.say("Escalier devant", "wait");

    expect(speaker.spoken).toEqual(["Stop. Voiture devant"]);
    speaker.endCurrent();
    expect(speaker.spoken).toEqual(["Stop. Voiture devant", "Escalier devant"]);
  });

  test("only the newest warning waits", () => {
    const { speaker, queue } = setup();
    queue.say("Assistance active.", "interrupt");
    queue.say("Escalier devant", "wait");
    queue.say("Poteau devant", "wait");

    speaker.endCurrent();
    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Assistance active.", "Poteau devant"]);
  });

  test("information waits for the end of the current phrase: it is sent only once", () => {
    const { speaker, queue } = setup();
    queue.say("Assistance active.", "interrupt");
    queue.say("Personne à gauche", "ifFree");
    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Assistance active.", "Personne à gauche"]);
  });

  test("information never takes the place of a warning that waits", () => {
    const { speaker, queue } = setup();
    queue.say("Assistance active.", "interrupt");
    queue.say("Escalier devant", "wait");
    queue.say("Panneau stop à droite", "ifFree");
    speaker.endCurrent();
    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Assistance active.", "Escalier devant"]);
  });

  test("a phrase that waited too long is dropped: it describes the past", () => {
    const { speaker, queue, at } = setup();
    queue.say("Assistance active.", "interrupt");
    queue.say("Escalier devant", "wait");
    at(2001);

    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Assistance active."]);
  });

  test("an urgent alert removes the warning that was waiting", () => {
    const { speaker, queue } = setup();
    queue.say("Assistance active.", "interrupt");
    queue.say("Escalier devant", "wait");
    queue.say("Stop. Poteau devant", "interrupt");
    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Assistance active.", "Stop. Poteau devant"]);
  });

  test("silence stops everything at once", () => {
    const { speaker, queue } = setup();
    queue.say("Escalier devant", "interrupt");
    queue.say("Poteau devant", "wait");

    queue.silence();
    speaker.endCurrent();

    expect(speaker.spoken).toEqual(["Escalier devant"]);
    expect(speaker.cancelled).toBe(1);
  });
});
