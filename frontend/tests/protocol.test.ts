import { describe, expect, test } from "vitest";

import { encodeFrame, helloMessage, parseServerMessage } from "../src/services/protocol";

describe("messages from the laptop", () => {
  test("a result with an alert is read", () => {
    const message = parseServerMessage(
      JSON.stringify({
        type: "result",
        version: 1,
        frame: 7,
        alert: { object: "car", level: "urgent", zone: "left", distance_m: 4.25 },
        processing_ms: 81,
      }),
    );

    expect(message).toEqual({
      type: "result",
      frame: 7,
      alert: { object: "car", level: "urgent", zone: "left", distanceM: 4.25 },
    });
  });

  test("ready says if distances can be spoken", () => {
    const message = parseServerMessage('{"type":"ready","version":1,"distances_calibrated":false}');

    expect(message).toEqual({ type: "ready", distancesCalibrated: false });
  });

  test("heartbeat and error are read", () => {
    expect(parseServerMessage('{"type":"heartbeat","version":1}')).toEqual({ type: "heartbeat" });
    expect(parseServerMessage('{"type":"error","version":1,"code":"busy"}')).toEqual({
      type: "error",
      code: "busy",
    });
  });

  test.each([
    ["not json", "{"],
    ["another version", '{"type":"heartbeat","version":2}'],
    ["unknown type", '{"type":"hello","version":1}'],
    [
      "unknown object",
      '{"type":"result","version":1,"frame":1,"alert":{"object":"dragon","level":"urgent","zone":"left","distance_m":1},"processing_ms":1}',
    ],
    [
      "negative distance",
      '{"type":"result","version":1,"frame":1,"alert":{"object":"car","level":"urgent","zone":"left","distance_m":-1},"processing_ms":1}',
    ],
    ["missing field", '{"type":"ready","version":1}'],
  ])("%s is refused", (_, text) => {
    expect(parseServerMessage(text)).toBeNull();
  });
});

describe("messages to the laptop", () => {
  test("hello carries the pairing code and the version", () => {
    expect(JSON.parse(helloMessage("abc"))).toEqual({ type: "hello", version: 1, token: "abc" });
  });

  test("a frame is a 4-byte number in big-endian, then the JPEG", () => {
    const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0x01]);

    const frame = new Uint8Array(encodeFrame(258, jpeg));

    expect([...frame]).toEqual([0, 0, 1, 2, 0xff, 0xd8, 0xff, 0x01]);
  });
});
