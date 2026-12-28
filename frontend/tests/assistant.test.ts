import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { phraseOf } from "../src/features/alerts/phrases";
import { VoiceQueue, type Speaker } from "../src/features/alerts/voiceQueue";
import {
  Assistant,
  type CameraPort,
  type Capture,
  type ConnectionHandlers,
  type FeedbackPort,
} from "../src/features/session/assistant";
import type { SessionState } from "../src/features/session/machine";
import type { Alert, DistanceWords, Nearby, ServerMessage } from "../src/services/protocol";

class InstantSpeaker implements Speaker {
  spoken: string[] = [];
  speak(text: string, onEnd: () => void): void {
    this.spoken.push(text);
    queueMicrotask(onEnd);
  }
  cancel(): void {
    // Nothing is playing for long in this fake.
  }
}

const NORMAL_LIGHT = new Uint8ClampedArray([30, 30, 30, 255, 200, 200, 200, 255]);
const DARK_LIGHT = new Uint8ClampedArray([30, 30, 30, 255, 40, 40, 40, 255]);

class FakeCamera implements CameraPort {
  answer: "ok" | "refused" | "unavailable" = "ok";
  light = NORMAL_LIGHT;
  /** False: another app took the camera, or the phone stopped it. */
  live = true;
  started = 0;
  stopped = 0;
  async start() {
    this.started += 1;
    return Promise.resolve(this.answer);
  }
  async capture(): Promise<Capture | null> {
    if (!this.live) return Promise.resolve(null);
    return Promise.resolve({ jpeg: new Uint8Array([0xff, 0xd8, 0xff]), rgba: this.light });
  }
  stop(): void {
    this.stopped += 1;
  }
}

class FakeLaptop {
  handlers: ConnectionHandlers | null = null;
  opened = 0;
  closed = 0;
  frames: ArrayBuffer[] = [];
  /** The number of the connection each image was sent on. */
  sentOn: number[] = [];

  connect = (handlers: ConnectionHandlers) => {
    this.opened += 1;
    const connection = this.opened;
    this.handlers = handlers;
    return {
      send: (frame: ArrayBuffer) => {
        this.frames.push(frame);
        this.sentOn.push(connection);
      },
      close: () => {
        this.closed += 1;
      },
    };
  };

  says(message: ServerMessage): void {
    this.handlers?.onMessage(message);
  }

  closes(code: number): void {
    this.handlers?.onClosed(code);
  }
}

class FakeFeedback implements FeedbackPort {
  cues: string[] = [];
  alerts: string[] = [];
  cue(kind: "start" | "stop" | "lost" | "back"): void {
    this.cues.push(kind);
  }
  alert(alert: Alert): void {
    this.alerts.push(`${alert.level}:${alert.zone}`);
  }
}

async function settle(): Promise<void> {
  for (let round = 0; round < 10; round += 1) {
    await Promise.resolve();
  }
}

function setup(token: string | null = "code") {
  const speaker = new InstantSpeaker();
  const camera = new FakeCamera();
  const laptop = new FakeLaptop();
  const feedback = new FakeFeedback();
  const states: SessionState[] = [];
  let gravity: { x: number; y: number; z: number } | null = { x: 0, y: 9.81, z: 0 };
  const assistant = new Assistant({
    token,
    camera,
    connect: laptop.connect,
    voice: new VoiceQueue(speaker, () => Date.now(), { maxWaitMs: 2000 }),
    feedback,
    gravity: () => gravity,
    onChange: (state) => states.push(state),
  });
  return {
    assistant,
    speaker,
    camera,
    laptop,
    feedback,
    states,
    tilt(value: { x: number; y: number; z: number }) {
      gravity = value;
    },
  };
}

async function startActive(world: ReturnType<typeof setup>, distances: DistanceWords = "meters") {
  world.assistant.start();
  await settle();
  world.laptop.says({ type: "ready", distances });
  await settle();
}

const CAR_LEFT: Alert = { object: "car", level: "urgent", zone: "left", distanceM: 4.2 };

const NOTHING_SEEN: ServerMessage = { type: "result", frame: 1, alert: null, around: [] };

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("starting and stopping", () => {
  test("a start opens the camera, then the connection, and says each step", async () => {
    const world = setup();

    await startActive(world);

    expect(world.camera.started).toBe(1);
    expect(world.laptop.opened).toBe(1);
    expect(world.speaker.spoken).toEqual(["Connexion.", "Assistance active."]);
    expect(world.feedback.cues).toEqual(["start"]);
    expect(world.states.at(-1)?.kind).toBe("active");
  });

  test("stopping closes everything and says so", async () => {
    const world = setup();
    await startActive(world);

    world.assistant.stop();
    await settle();

    expect(world.laptop.closed).toBe(1);
    expect(world.camera.stopped).toBe(1);
    expect(world.speaker.spoken.at(-1)).toBe("Assistance arrêtée.");
    expect(world.feedback.cues.at(-1)).toBe("stop");
  });

  test("one touch tells what is around, the nearest first", async () => {
    const world = setup();
    await startActive(world);
    const around: Nearby[] = [
      { object: "person", zone: "center", distanceM: 2.2 },
      { object: "car", zone: "left", distanceM: null },
    ];
    world.laptop.says({ type: "result", frame: 1, alert: null, around });

    world.assistant.tap();

    expect(world.speaker.spoken.at(-1)).toBe("Personne devant, 2 mètres. Voiture à gauche.");
  });

  test("with nothing around, one touch never promises that the way is free", async () => {
    const world = setup();
    await startActive(world);
    world.laptop.says({ type: "result", frame: 1, alert: null, around: [] });

    world.assistant.tap();

    expect(world.speaker.spoken.at(-1)).toBe("Assistance active. Rien de détecté.");
  });

  test("before the first answer of the laptop, one touch only tells the state", async () => {
    const world = setup();
    await startActive(world);

    world.assistant.tap();

    expect(world.speaker.spoken.at(-1)).toBe("Assistance active.");
  });

  test("what was around before a lost connection is forgotten", async () => {
    const world = setup();
    await startActive(world);
    const around: Nearby[] = [{ object: "person", zone: "center", distanceM: 2 }];
    world.laptop.says({ type: "result", frame: 1, alert: null, around });
    await vi.advanceTimersByTimeAsync(4000);
    world.laptop.says({ type: "ready", distances: "meters" });
    await settle();

    world.assistant.tap();

    expect(world.speaker.spoken.at(-1)).toBe("Assistance active.");
  });
});

describe("images and alerts", () => {
  test("only one image is in flight: the next one leaves after the answer", async () => {
    const world = setup();
    await startActive(world);
    expect(world.laptop.frames).toHaveLength(1);

    await vi.advanceTimersByTimeAsync(500);
    expect(world.laptop.frames).toHaveLength(1);

    world.laptop.says({ type: "result", frame: 1, alert: null, around: [] });
    await settle();
    expect(world.laptop.frames).toHaveLength(2);
  });

  test("a very fast laptop never receives more than 10 images per second", async () => {
    const world = setup();
    await startActive(world);

    // An empty street is analysed in a few milliseconds. The laptop refuses more than 15.
    let answered = 0;
    for (let elapsed = 0; elapsed < 1000; elapsed += 10) {
      if (world.laptop.frames.length > answered) {
        answered = world.laptop.frames.length;
        world.laptop.says({ type: "result", frame: answered, alert: null, around: [] });
      }
      await vi.advanceTimersByTimeAsync(10);
    }

    expect(world.laptop.frames.length).toBeGreaterThanOrEqual(9);
    expect(world.laptop.frames.length).toBeLessThanOrEqual(11);
  });

  test("an urgent alert is spoken, felt and placed on its side", async () => {
    const world = setup();
    await startActive(world);

    world.laptop.says({ type: "result", frame: 1, alert: CAR_LEFT, around: [] });
    await settle();

    expect(world.speaker.spoken.at(-1)).toBe("Voiture à gauche, 4 mètres");
    expect(world.feedback.alerts).toEqual(["urgent:left"]);
  });

  test("without the phone's correction, no number is spoken", async () => {
    const world = setup();
    await startActive(world, "none");

    world.laptop.says({ type: "result", frame: 1, alert: CAR_LEFT, around: [] });
    await settle();

    expect(world.speaker.spoken.at(-1)).toBe(phraseOf(CAR_LEFT, "none"));
  });
});

describe("never fail silently", () => {
  test("1.5 seconds without news: the pause is said at once, then it tries again", async () => {
    const world = setup();
    await startActive(world);

    await vi.advanceTimersByTimeAsync(1600);

    expect(world.speaker.spoken.at(-1)).toBe("Connexion perdue. Assistance en pause.");
    expect(world.feedback.cues.at(-1)).toBe("lost");
    expect(world.states.at(-1)?.kind).toBe("reconnecting");

    await vi.advanceTimersByTimeAsync(2100);
    expect(world.laptop.opened).toBe(2);

    world.laptop.says({ type: "ready", distances: "meters" });
    await settle();
    expect(world.speaker.spoken.at(-1)).toBe("Assistance active.");
    expect(world.feedback.cues.at(-1)).toBe("back");
  });

  test("a laptop that is off is said, and found again when it starts", async () => {
    const world = setup();
    world.assistant.start();
    await settle();

    world.laptop.closes(1006);
    await settle();
    expect(world.speaker.spoken.at(-1)).toContain("Ordinateur introuvable");
    world.assistant.tap();
    expect(world.speaker.spoken.at(-1)).toContain("Ordinateur introuvable");

    await vi.advanceTimersByTimeAsync(2100);
    expect(world.laptop.opened).toBe(2);
    world.laptop.says({ type: "ready", distances: "none" });
    await settle();
    expect(world.speaker.spoken.at(-1)).toBe("Assistance active.");
  });

  test("a laptop that never answers is said too, and each try ends", async () => {
    const world = setup();
    world.assistant.start();
    await settle();

    await vi.advanceTimersByTimeAsync(5100);
    expect(world.speaker.spoken.at(-1)).toContain("Ordinateur introuvable");
    expect(world.laptop.closed).toBe(1);

    await vi.advanceTimersByTimeAsync(2100);
    expect(world.laptop.opened).toBe(2);
    await vi.advanceTimersByTimeAsync(7200);
    expect(world.laptop.opened).toBe(3);
  });

  test("the waiting time of the connection does not cut a working session", async () => {
    const world = setup();
    await startActive(world);

    for (let step = 0; step < 14; step += 1) {
      await vi.advanceTimersByTimeAsync(500);
      world.laptop.says(NOTHING_SEEN);
    }

    expect(world.laptop.closed).toBe(0);
    expect(world.states.at(-1)?.kind).toBe("active");
  });

  test("heartbeats keep the session alive while one image takes longer", async () => {
    const world = setup();
    await startActive(world);

    for (let step = 0; step < 5; step += 1) {
      await vi.advanceTimersByTimeAsync(500);
      world.laptop.says({ type: "heartbeat" });
    }

    expect(world.states.at(-1)?.kind).toBe("active");
  });

  test("heartbeats do not hide an AI that no longer answers the images", async () => {
    const world = setup();
    await startActive(world);

    for (let step = 0; step < 7; step += 1) {
      await vi.advanceTimersByTimeAsync(500);
      world.laptop.says({ type: "heartbeat" });
    }

    expect(world.states.at(-1)?.kind).toBe("reconnecting");
    expect(world.speaker.spoken.at(-1)).toBe("Connexion perdue. Assistance en pause.");
  });

  test("a camera that stops is said, with what to do", async () => {
    const world = setup();
    await startActive(world);
    world.laptop.says(NOTHING_SEEN);
    world.camera.live = false;

    for (let step = 0; step < 8; step += 1) {
      await vi.advanceTimersByTimeAsync(500);
      world.laptop.says({ type: "heartbeat" });
    }

    expect(world.states.at(-1)).toMatchObject({ kind: "error", reason: "cameraStopped" });
    expect(world.speaker.spoken.at(-1)).toContain("La caméra s'est arrêtée");

    world.camera.live = true;
    world.assistant.start();
    await settle();
    expect(world.camera.started).toBe(2);
  });

  test("one missed image does not stop the next ones", async () => {
    const world = setup();
    world.camera.live = false;
    await startActive(world);
    expect(world.laptop.frames).toHaveLength(0);

    world.camera.live = true;
    await vi.advanceTimersByTimeAsync(300);

    expect(world.laptop.frames).toHaveLength(1);
  });

  test("after a short Wi-Fi cut, the laptop still busy with the old session is asked again", async () => {
    const world = setup();
    await startActive(world);
    await vi.advanceTimersByTimeAsync(1600);
    await vi.advanceTimersByTimeAsync(2100);
    expect(world.laptop.opened).toBe(2);

    world.laptop.closes(4409);
    await settle();
    expect(world.states.at(-1)?.kind).toBe("reconnecting");

    await vi.advanceTimersByTimeAsync(2100);
    world.laptop.says({ type: "ready", distances: "meters" });
    await settle();
    expect(world.speaker.spoken.at(-1)).toBe("Assistance active.");
  });

  test("a refused camera is explained, and no connection is opened", async () => {
    const world = setup();
    world.camera.answer = "refused";

    world.assistant.start();
    await settle();

    expect(world.speaker.spoken.at(-1)).toContain("Caméra refusée");
    expect(world.laptop.opened).toBe(0);
    expect(world.states.at(-1)).toMatchObject({ kind: "error", reason: "cameraRefused" });
  });

  test("a refused pairing code is explained, and not retried alone", async () => {
    const world = setup();
    world.assistant.start();
    await settle();

    world.laptop.closes(4401);
    await vi.advanceTimersByTimeAsync(5000);

    expect(world.speaker.spoken.at(-1)).toContain("Code refusé");
    expect(world.laptop.opened).toBe(1);
  });

  test("without a pairing code, the person is told what to do", async () => {
    const world = setup(null);

    world.assistant.start();
    await settle();

    expect(world.speaker.spoken.at(-1)).toContain("Scannez le code");
    expect(world.camera.started).toBe(0);
  });
});

describe("the phone checks itself", () => {
  test("a dark image is said after it lasts", async () => {
    const world = setup();
    await startActive(world);
    world.camera.light = DARK_LIGHT;

    for (let step = 0; step < 25; step += 1) {
      await vi.advanceTimersByTimeAsync(100);
      world.laptop.says({ type: "result", frame: step, alert: null, around: [] });
      await settle();
    }

    expect(world.speaker.spoken).toContain("Trop sombre. Détection limitée.");
  });

  test("a camera looking at the ground is said after it lasts", async () => {
    const world = setup();
    await startActive(world);
    world.tilt({ x: 0, y: 3, z: 9.3 });

    for (let step = 0; step < 25; step += 1) {
      await vi.advanceTimersByTimeAsync(100);
      world.laptop.says({ type: "result", frame: step, alert: null, around: [] });
      await settle();
    }

    expect(world.speaker.spoken).toContain("Inclinez le téléphone vers le haut.");
  });
});

describe("an image belongs to its connection", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  test("an image taken before a reconnection is never sent on the new connection", async () => {
    const world = setup();
    const waiting: (() => void)[] = [];
    const capture = { jpeg: new Uint8Array([0xff, 0xd8, 0xff]), rgba: NORMAL_LIGHT };
    world.assistant.start();
    await settle();
    world.laptop.says({ type: "ready", distances: "meters" });
    await settle();
    expect(world.laptop.sentOn).toEqual([1]);

    // From now on the camera is slow: each image waits until we release it.
    world.camera.capture = async () =>
      new Promise((resolve) => {
        waiting.push(() => {
          resolve(capture);
        });
      });
    world.laptop.says({ type: "result", frame: 1, alert: null, around: [] });
    await settle();
    vi.advanceTimersByTime(1500);
    vi.advanceTimersByTime(2000);
    world.laptop.says({ type: "ready", distances: "meters" });
    await settle();
    for (const release of waiting) {
      release();
    }
    await settle();

    expect(world.laptop.opened).toBe(2);
    expect(world.laptop.sentOn).toEqual([1, 2]);
  });
});
