/**
 * Drives one walk: camera, connection, voice, sounds and vibration, following the session states.
 * It talks to the outside world only through small ports, so it is tested without a phone.
 */
import { errors, spoken } from "../../i18n/fr";
import { encodeFrame, type Alert, type Nearby, type ServerMessage } from "../../services/protocol";
import { describeAround, phraseOf } from "../alerts/phrases";
import type { Urgency, VoiceQueue } from "../alerts/voiceQueue";
import { ConditionReporter, cameraDownAngleDeg, lightOf } from "../camera/checks";
import { initialState, reduce, type SessionEvent, type SessionState } from "./machine";

/** The laptop answers every image, and sends a heartbeat when idle: silence means trouble. */
const SILENCE_MS = 1500;
/** Heartbeats prove that the laptop is there, not that the AI answers the images. */
const NO_RESULT_MS = 3000;
const CAPTURE_RETRY_MS = 250;
const RETRY_MS = 2000;
/** 10 images per second. The laptop closes the connection above 15, to stop a flood. */
const MIN_IMAGE_GAP_MS = 100;
/** A laptop that is off often gives no answer at all: the phone must not wait in silence. */
const CONNECT_MS = 5000;
const WATCH_EVERY_MS = 250;
/** Above this, the camera mostly sees the ground. To tune with the real phone in phase 8. */
const MAX_CAMERA_DOWN_DEG = 35;
const CHECK_CONFIRM_MS = 2000;
const CHECK_REPEAT_MS = 30_000;

export interface Capture {
  readonly jpeg: Uint8Array;
  /** A small copy of the image, as red, green, blue, alpha values. */
  readonly rgba: Uint8ClampedArray;
}

export interface CameraPort {
  start(): Promise<"ok" | "refused" | "unavailable">;
  /** `null` when there is no new image. Never the last image again. */
  capture(): Promise<Capture | null>;
  stop(): void;
}

export interface ConnectionHandlers {
  onMessage(message: ServerMessage): void;
  onClosed(code: number): void;
}

export interface ConnectionPort {
  send(frame: ArrayBuffer): void;
  close(): void;
}

export interface FeedbackPort {
  cue(kind: "start" | "stop" | "lost" | "back"): void;
  alert(alert: Alert): void;
}

export interface AssistantDeps {
  readonly token: string | null;
  readonly camera: CameraPort;
  readonly connect: (handlers: ConnectionHandlers) => ConnectionPort;
  readonly voice: VoiceQueue;
  readonly feedback: FeedbackPort;
  readonly gravity: () => { x: number; y: number; z: number } | null;
  readonly onChange: (state: SessionState) => void;
}

const URGENCY: Record<Alert["level"], Urgency> = {
  urgent: "interrupt",
  warning: "wait",
  information: "ifFree",
};

export class Assistant {
  private state: SessionState;
  private connection: ConnectionPort | null = null;
  /** Each connection gets a number: callbacks from an older one are ignored. */
  private generation = 0;
  private lastMessageAt = 0;
  private lastResultAt = 0;
  private cameraFailing = false;
  private frameId = 0;
  private lastImageAt = 0;
  /** `null` until the laptop answers: the phone must not say that it sees nothing. */
  private around: readonly Nearby[] | null = null;
  private watch: ReturnType<typeof setInterval> | null = null;
  private retry: ReturnType<typeof setTimeout> | null = null;
  private attempt: ReturnType<typeof setTimeout> | null = null;
  private readonly dark = new ConditionReporter({
    confirmMs: CHECK_CONFIRM_MS,
    repeatMs: CHECK_REPEAT_MS,
  });
  private readonly covered = new ConditionReporter({
    confirmMs: CHECK_CONFIRM_MS,
    repeatMs: CHECK_REPEAT_MS,
  });
  private readonly tilted = new ConditionReporter({
    confirmMs: CHECK_CONFIRM_MS,
    repeatMs: CHECK_REPEAT_MS,
  });

  constructor(private readonly deps: AssistantDeps) {
    this.state = initialState(deps.token !== null);
  }

  get current(): SessionState {
    return this.state;
  }

  start(): void {
    this.dispatch({ type: "start" });
  }

  stop(): void {
    this.dispatch({ type: "stop" });
  }

  /** One touch tells what is around, or what is wrong, without looking. */
  tap(): void {
    if (this.state.kind === "active") {
      const { around } = this;
      const answer = around === null ? spoken.active : describeAround(around, this.state.distances);
      this.deps.voice.say(answer, "interrupt");
    } else if (this.state.kind === "reconnecting") {
      this.sayPaused(this.state.laptopFound);
    }
  }

  private sayPaused(laptopFound: boolean): void {
    this.deps.voice.say(laptopFound ? spoken.lost : spoken.notFound, "interrupt");
  }

  private dispatch(event: SessionEvent): void {
    const before = this.state;
    this.state = reduce(before, event);
    if (this.state.kind !== before.kind || this.state.kind === "error") {
      this.enter(before);
    }
    this.deps.onChange(this.state);
  }

  private enter(before: SessionState): void {
    const state = this.state;
    switch (state.kind) {
      case "requestingCamera":
        void this.openCamera();
        return;
      case "connecting":
        this.deps.voice.say(spoken.connecting, "interrupt");
        this.openConnection();
        return;
      case "active":
        this.deps.voice.say(spoken.active, "interrupt");
        this.deps.feedback.cue(before.kind === "reconnecting" ? "back" : "start");
        this.lastMessageAt = Date.now();
        this.lastResultAt = Date.now();
        this.cameraFailing = false;
        this.around = null;
        this.startWatch();
        void this.sendNextImage();
        return;
      case "reconnecting":
        this.dropConnection();
        this.stopWatch();
        this.sayPaused(state.laptopFound);
        this.deps.feedback.cue("lost");
        this.scheduleRetry();
        return;
      case "error":
        this.dropConnection();
        this.stopWatch();
        this.deps.camera.stop();
        this.deps.voice.say(errors[state.reason].spoken, "interrupt");
        return;
      case "idle":
        this.dropConnection();
        this.stopWatch();
        this.deps.camera.stop();
        this.deps.voice.silence();
        this.deps.voice.say(spoken.stopped, "interrupt");
        this.deps.feedback.cue("stop");
        return;
    }
  }

  private async openCamera(): Promise<void> {
    const answer = await this.deps.camera.start();
    if (this.state.kind !== "requestingCamera") {
      return;
    }
    if (answer === "ok") {
      this.dispatch({ type: "cameraReady" });
    } else {
      this.dispatch({ type: answer === "refused" ? "cameraRefused" : "cameraUnavailable" });
    }
  }

  private openConnection(): void {
    this.dropConnection();
    this.generation += 1;
    const generation = this.generation;
    this.connection = this.deps.connect({
      onMessage: (message) => {
        if (generation === this.generation) {
          this.received(message);
        }
      },
      onClosed: (code) => {
        if (generation === this.generation) {
          this.clearAttempt();
          this.connection = null;
          this.dispatch({ type: "closed", code });
          if (this.state.kind === "reconnecting") {
            this.scheduleRetry();
          }
        }
      },
    });
    this.attempt = setTimeout(() => {
      this.attempt = null;
      this.dropConnection();
      this.dispatch({ type: "silence" });
      this.scheduleRetry();
    }, CONNECT_MS);
  }

  private clearAttempt(): void {
    if (this.attempt !== null) {
      clearTimeout(this.attempt);
      this.attempt = null;
    }
  }

  private dropConnection(): void {
    this.clearRetry();
    this.clearAttempt();
    this.generation += 1;
    const connection = this.connection;
    this.connection = null;
    connection?.close();
  }

  private received(message: ServerMessage): void {
    this.lastMessageAt = Date.now();
    if (message.type === "ready") {
      this.clearAttempt();
      this.dispatch({ type: "connected", distances: message.distances });
    } else if (message.type === "result" && this.state.kind === "active") {
      this.lastResultAt = Date.now();
      this.around = message.around;
      if (message.alert !== null) {
        this.announce(message.alert);
      }
      void this.sendNextImage();
    }
  }

  private announce(alert: Alert): void {
    if (this.state.kind !== "active") {
      return;
    }
    this.deps.feedback.alert(alert);
    this.deps.voice.say(phraseOf(alert, this.state.distances), URGENCY[alert.level]);
  }

  /** One image at a time: the next one leaves only after the answer, so nothing waits in line. */
  private async sendNextImage(): Promise<void> {
    const connection = this.connection;
    if (this.state.kind !== "active" || connection === null) {
      return;
    }
    const waitMs = this.lastImageAt + MIN_IMAGE_GAP_MS - Date.now();
    if (waitMs > 0) {
      await new Promise((resolve) => setTimeout(resolve, waitMs));
      if (!this.isActive() || connection !== this.openedConnection()) {
        return;
      }
    }
    const capture = await this.deps.camera.capture();
    // While the camera worked, the person may have stopped, or the connection may have changed:
    // an image taken for an old connection is dropped, so only one image is ever in flight.
    if (!this.isActive() || connection !== this.openedConnection()) {
      return;
    }
    this.cameraFailing = capture === null;
    if (capture === null) {
      setTimeout(() => {
        if (connection === this.openedConnection()) {
          void this.sendNextImage();
        }
      }, CAPTURE_RETRY_MS);
      return;
    }
    this.checkPhone(capture);
    this.frameId = (this.frameId + 1) % 2 ** 32;
    this.lastImageAt = Date.now();
    connection.send(encodeFrame(this.frameId, capture.jpeg));
  }

  /** Read through methods: the state and the connection can change while an `await` waits. */
  private isActive(): boolean {
    return this.state.kind === "active";
  }

  private openedConnection(): ConnectionPort | null {
    return this.connection;
  }

  private checkPhone(capture: Capture): void {
    const now = Date.now();
    const light = lightOf(capture.rgba);
    const gravity = this.deps.gravity();
    const angle = gravity === null ? null : cameraDownAngleDeg(gravity);
    if (this.covered.update(light === "covered", now)) {
      this.deps.voice.say(spoken.covered, "wait");
    }
    if (this.dark.update(light === "dark", now)) {
      this.deps.voice.say(spoken.dark, "wait");
    }
    if (this.tilted.update(angle !== null && angle > MAX_CAMERA_DOWN_DEG, now)) {
      this.deps.voice.say(spoken.tilt, "wait");
    }
  }

  private startWatch(): void {
    this.stopWatch();
    this.watch = setInterval(() => {
      if (this.state.kind !== "active") {
        return;
      }
      const now = Date.now();
      if (now - this.lastMessageAt >= SILENCE_MS) {
        this.dispatch({ type: "silence" });
      } else if (now - this.lastResultAt >= NO_RESULT_MS) {
        this.dispatch({ type: this.cameraFailing ? "cameraStopped" : "silence" });
      }
    }, WATCH_EVERY_MS);
  }

  private stopWatch(): void {
    if (this.watch !== null) {
      clearInterval(this.watch);
      this.watch = null;
    }
  }

  private scheduleRetry(): void {
    this.clearRetry();
    this.retry = setTimeout(() => {
      this.retry = null;
      if (this.state.kind === "reconnecting") {
        this.openConnection();
      }
    }, RETRY_MS);
  }

  private clearRetry(): void {
    if (this.retry !== null) {
      clearTimeout(this.retry);
      this.retry = null;
    }
  }
}
