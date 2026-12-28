import { afterEach, describe, expect, test, vi } from "vitest";

import { BrowserCamera } from "../src/features/camera/camera";
import { loadSettings, saveSettings, DEFAULT_SETTINGS } from "../src/features/settings/settings";
import { readPairingCode, rememberCode, socketAddress } from "../src/services/pairing";
import { openConnection } from "../src/services/socket";

describe("the pairing code", () => {
  const code = "A".repeat(43);

  test("is read from the part after #, then removed from the address bar", () => {
    // As in a real browser: the address changes at once when the history is replaced.
    const location = { hash: `#token=${code}`, pathname: "/", search: "" };
    const replaceState = vi.fn(() => {
      location.hash = "";
    });

    const found = readPairingCode(location, { replaceState });

    expect(found).toBe(code);
    expect(replaceState).toHaveBeenCalledWith(null, "", "/");
  });

  test.each([
    ["nothing", ""],
    ["too short", "#token=abc"],
    ["strange characters", `#token=${"A".repeat(40)}<script>`],
  ])("%s gives no code", (_, hash) => {
    expect(readPairingCode({ hash, pathname: "/", search: "" }, { replaceState: vi.fn() })).toBe(
      null,
    );
  });

  test("a scanned code is remembered for the next visits, and a new scan replaces it", () => {
    const kept = new Map<string, string>();
    const store = {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => kept.set(key, value),
    };
    const other = "B".repeat(43);

    expect(rememberCode(store, null)).toBe(null);
    expect(rememberCode(store, code)).toBe(code);
    expect(rememberCode(store, null)).toBe(code);
    expect(rememberCode(store, other)).toBe(other);
    expect(rememberCode(store, null)).toBe(other);
  });

  test("a damaged remembered code is not used", () => {
    const store = { getItem: () => "<script>", setItem: vi.fn() };

    expect(rememberCode(store, null)).toBe(null);
  });

  test("the socket address follows the page: secure page, secure socket", () => {
    expect(socketAddress({ protocol: "https:", host: "192.168.1.20:8443" })).toBe(
      "wss://192.168.1.20:8443/ws",
    );
    expect(socketAddress({ protocol: "http:", host: "127.0.0.1:8443" })).toBe(
      "ws://127.0.0.1:8443/ws",
    );
  });
});

class FakeSocket {
  static last: FakeSocket | null = null;
  binaryType = "blob";
  sent: (string | ArrayBuffer)[] = [];
  closedWith: number | null = null;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.last = this;
  }

  send(data: string | ArrayBuffer): void {
    this.sent.push(data);
  }

  close(code?: number): void {
    this.closedWith = code ?? 1000;
  }
}

describe("the connection to the laptop", () => {
  function open() {
    const onMessage = vi.fn();
    const onClosed = vi.fn();
    const connection = openConnection(
      "wss://laptop/ws",
      "secret-code",
      { onMessage, onClosed },
      FakeSocket,
    );
    const socket = FakeSocket.last;
    if (socket === null) {
      throw new Error("no socket");
    }
    return { connection, socket, onMessage, onClosed };
  }

  test("the code is the first message, never in the address", () => {
    const { socket } = open();

    socket.onopen?.();

    expect(socket.url).toBe("wss://laptop/ws");
    expect(socket.binaryType).toBe("arraybuffer");
    expect(JSON.parse(socket.sent[0] as string)).toEqual({
      type: "hello",
      version: 1,
      token: "secret-code",
    });
  });

  test("valid messages are passed on", () => {
    const { socket, onMessage } = open();

    socket.onmessage?.({ data: '{"type":"heartbeat","version":1}' });

    expect(onMessage).toHaveBeenCalledWith({ type: "heartbeat" });
  });

  test("an invalid message ends the connection: never silently ignored", () => {
    const { socket, onMessage, onClosed } = open();

    socket.onmessage?.({ data: '{"type":"result","version":9}' });

    expect(onMessage).not.toHaveBeenCalled();
    expect(socket.closedWith).toBe(1003);
    expect(onClosed).toHaveBeenCalledWith(1003);
  });

  test("a close from the laptop is passed on once, with its code", () => {
    const { socket, onClosed } = open();

    socket.onclose?.({ code: 4409 });
    socket.onclose?.({ code: 4409 });

    expect(onClosed).toHaveBeenCalledTimes(1);
    expect(onClosed).toHaveBeenCalledWith(4409);
  });

  test("closing from the phone does not report it back", () => {
    const { connection, socket, onClosed } = open();

    connection.close();
    socket.onclose?.({ code: 1000 });

    expect(onClosed).not.toHaveBeenCalled();
  });
});

describe("the camera", () => {
  function phoneCamera() {
    const track = { readyState: "live", muted: false, stop: vi.fn() };
    const stream = { getTracks: () => [track], getVideoTracks: () => [track] };
    vi.stubGlobal("navigator", {
      mediaDevices: { getUserMedia: () => Promise.resolve(stream) },
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    vi.spyOn(HTMLVideoElement.prototype, "videoWidth", "get").mockReturnValue(960);
    vi.spyOn(HTMLVideoElement.prototype, "videoHeight", "get").mockReturnValue(540);
    const context = {
      drawImage: vi.fn(),
      getImageData: () => ({ data: new Uint8ClampedArray([1, 2, 3, 255]) }),
    };
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
    vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((done) => {
      done({ arrayBuffer: () => Promise.resolve(new ArrayBuffer(3)) } as Blob);
    });
    return track;
  }

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  test("a live camera gives images", async () => {
    phoneCamera();
    const camera = new BrowserCamera();

    expect(await camera.start()).toBe("ok");
    expect(await camera.capture()).not.toBeNull();
  });

  test.each([{ readyState: "ended" }, { muted: true }])(
    "a camera stopped by the phone (%o) gives nothing, never its last image again",
    async (change) => {
      const track = phoneCamera();
      const camera = new BrowserCamera();
      await camera.start();
      Object.assign(track, change);

      expect(await camera.capture()).toBeNull();
    },
  );
});

describe("settings", () => {
  test("are kept on the phone and read back", () => {
    const storage = new Map<string, string>();
    const store = {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
    };

    saveSettings(store, { voiceRate: "fast", vibration: false, welcomed: true });

    expect(loadSettings(store)).toEqual({ voiceRate: "fast", vibration: false, welcomed: true });
  });

  test("anything strange gives the defaults", () => {
    const store = { getItem: () => '{"voiceRate":"turbo"}', setItem: vi.fn() };

    expect(loadSettings(store)).toEqual(DEFAULT_SETTINGS);
  });
});
