/**
 * Protocol version 1, the same as the laptop (backend/src/basira/infrastructure/web/protocol.py).
 * Every message from the laptop is checked before use: one that does not match is refused.
 */
import { z } from "zod";

export const PROTOCOL_VERSION = 1;

const OBJECTS = [
  "person",
  "bicycle",
  "car",
  "motorcycle",
  "bus",
  "truck",
  "stop_sign",
  "crosswalk",
  "stairs",
  "pole",
] as const;

export type ObjectName = (typeof OBJECTS)[number];
export type Level = "information" | "warning" | "urgent";
export type Zone = "left" | "center" | "right";

/** How a distance may be spoken: not at all, only "proche", or in meters. */
export type DistanceWords = "none" | "near" | "meters";

export interface Nearby {
  readonly object: ObjectName;
  readonly zone: Zone;
  /** `null` when the laptop could not measure it. */
  readonly distanceM: number | null;
}

export interface Alert extends Nearby {
  readonly level: Level;
}

export type ServerMessage =
  | { readonly type: "ready"; readonly distances: DistanceWords }
  | {
      readonly type: "result";
      readonly frame: number;
      readonly alert: Alert | null;
      /** What to say when the person asks what is around, the nearest first. */
      readonly around: readonly Nearby[];
    }
  | { readonly type: "heartbeat" }
  | { readonly type: "error"; readonly code: string };

const version = z.literal(PROTOCOL_VERSION);

const nearbySchema = z.strictObject({
  object: z.enum(OBJECTS),
  zone: z.enum(["left", "center", "right"]),
  distance_m: z.number().nonnegative().max(1000).nullable(),
});

const alertSchema = nearbySchema.extend({
  level: z.enum(["information", "warning", "urgent"]),
});

const messageSchema = z.discriminatedUnion("type", [
  z.strictObject({
    type: z.literal("ready"),
    version,
    distances: z.enum(["none", "near", "meters"]),
  }),
  z.strictObject({
    type: z.literal("result"),
    version,
    frame: z.number().int().nonnegative(),
    alert: alertSchema.nullable(),
    around: z.array(nearbySchema).max(10),
    processing_ms: z.number().nonnegative(),
  }),
  z.strictObject({ type: z.literal("heartbeat"), version }),
  z.strictObject({ type: z.literal("error"), version, code: z.string().max(64) }),
]);

/** Return the message, or `null` if it is not a valid message of this version. */
export function parseServerMessage(text: string): ServerMessage | null {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    // Not JSON: refused like any other invalid message.
    return null;
  }
  const parsed = messageSchema.safeParse(raw);
  if (!parsed.success) {
    return null;
  }
  const message = parsed.data;
  switch (message.type) {
    case "ready":
      return { type: "ready", distances: message.distances };
    case "result":
      return {
        type: "result",
        frame: message.frame,
        alert:
          message.alert === null
            ? null
            : { ...nearbyOf(message.alert), level: message.alert.level },
        around: message.around.map(nearbyOf),
      };
    case "heartbeat":
      return { type: "heartbeat" };
    case "error":
      return { type: "error", code: message.code };
  }
}

function nearbyOf(value: z.infer<typeof nearbySchema>): Nearby {
  return { object: value.object, zone: value.zone, distanceM: value.distance_m };
}

export function helloMessage(token: string): string {
  return JSON.stringify({ type: "hello", version: PROTOCOL_VERSION, token });
}

/** 4 bytes for the frame number, big-endian, then the JPEG image. */
export function encodeFrame(frameId: number, jpeg: Uint8Array): ArrayBuffer {
  const buffer = new ArrayBuffer(4 + jpeg.byteLength);
  new DataView(buffer).setUint32(0, frameId, false);
  new Uint8Array(buffer, 4).set(jpeg);
  return buffer;
}
