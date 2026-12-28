/** The back camera of the phone. Images stay in memory: they are compressed, sent, then gone. */
import type { CameraPort, Capture } from "../session/assistant";

/** Small enough for the Wi-Fi, large enough to see. The laptop refuses more than 1920 pixels. */
const SEND_WIDTH_PX = 960;
const JPEG_QUALITY = 0.7;
/** A tiny copy is enough to judge the light. */
const CHECK_WIDTH_PX = 32;
const CHECK_HEIGHT_PX = 18;

export class BrowserCamera implements CameraPort {
  private stream: MediaStream | null = null;
  private readonly video = document.createElement("video");
  private readonly canvas = document.createElement("canvas");
  private readonly small = document.createElement("canvas");

  async start(): Promise<"ok" | "refused" | "unavailable"> {
    if (
      !("mediaDevices" in navigator) ||
      typeof navigator.mediaDevices.getUserMedia !== "function"
    ) {
      return "unavailable";
    }
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "environment", width: { ideal: SEND_WIDTH_PX } },
      });
    } catch (error) {
      const name = error instanceof DOMException ? error.name : "";
      return name === "NotAllowedError" || name === "SecurityError" ? "refused" : "unavailable";
    }
    this.video.muted = true;
    this.video.playsInline = true;
    this.video.srcObject = this.stream;
    await this.video.play();
    return "ok";
  }

  async capture(): Promise<Capture | null> {
    const { videoWidth, videoHeight } = this.video;
    // When the phone takes the camera away, the video keeps showing its last image.
    const track = this.stream?.getVideoTracks()[0];
    const isLive = track?.readyState === "live" && !track.muted;
    if (!isLive || videoWidth === 0 || videoHeight === 0) {
      return null;
    }
    const scale = Math.min(1, SEND_WIDTH_PX / videoWidth);
    this.canvas.width = Math.round(videoWidth * scale);
    this.canvas.height = Math.round(videoHeight * scale);
    this.canvas
      .getContext("2d")
      ?.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);

    this.small.width = CHECK_WIDTH_PX;
    this.small.height = CHECK_HEIGHT_PX;
    const smallContext = this.small.getContext("2d", { willReadFrequently: true });
    smallContext?.drawImage(this.video, 0, 0, CHECK_WIDTH_PX, CHECK_HEIGHT_PX);
    const rgba = smallContext?.getImageData(0, 0, CHECK_WIDTH_PX, CHECK_HEIGHT_PX).data;

    const blob = await new Promise<Blob | null>((resolve) => {
      this.canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY);
    });
    if (blob === null || rgba === undefined) {
      return null;
    }
    return { jpeg: new Uint8Array(await blob.arrayBuffer()), rgba };
  }

  stop(): void {
    for (const track of this.stream?.getTracks() ?? []) {
      track.stop();
    }
    this.stream = null;
    this.video.srcObject = null;
  }
}

/** The last gravity the phone felt, for the "tilted down" check. */
export function watchGravity(): () => { x: number; y: number; z: number } | null {
  let last: { x: number; y: number; z: number } | null = null;
  window.addEventListener("devicemotion", (event) => {
    const gravity = event.accelerationIncludingGravity;
    if (gravity?.x != null && gravity.y != null && gravity.z != null) {
      last = { x: gravity.x, y: gravity.y, z: gravity.z };
    }
  });
  return () => last;
}

/** Keeps the screen on while the assistant works: the camera stops when the screen turns off. */
export class ScreenKeeper {
  private lock: WakeLockSentinel | null = null;
  private wanted = false;

  constructor() {
    document.addEventListener("visibilitychange", () => {
      if (this.wanted && document.visibilityState === "visible") {
        void this.acquire();
      }
    });
  }

  keepOn(on: boolean): void {
    this.wanted = on;
    if (on) {
      void this.acquire();
    } else {
      void this.lock?.release();
      this.lock = null;
    }
  }

  private async acquire(): Promise<void> {
    if (!("wakeLock" in navigator) || this.lock !== null) {
      return;
    }
    try {
      this.lock = await navigator.wakeLock.request("screen");
      this.lock.addEventListener("release", () => {
        this.lock = null;
      });
    } catch {
      // Refused by a battery saver: the assistant still works while the screen is on.
      this.lock = null;
    }
  }
}
