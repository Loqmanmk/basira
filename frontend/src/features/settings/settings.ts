/** The few choices of the person, kept on the phone only. Nothing personal is stored. */
import { z } from "zod";

const KEY = "basira.settings";

const schema = z.strictObject({
  voiceRate: z.enum(["slow", "normal", "fast"]),
  vibration: z.boolean(),
  /** The welcome and the practice were done once. */
  welcomed: z.boolean(),
});

export type Settings = z.infer<typeof schema>;

export const DEFAULT_SETTINGS: Settings = { voiceRate: "normal", vibration: true, welcomed: false };

interface Store {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function loadSettings(store: Store): Settings {
  try {
    const parsed = schema.safeParse(JSON.parse(store.getItem(KEY) ?? "null"));
    return parsed.success ? parsed.data : DEFAULT_SETTINGS;
  } catch {
    // Broken settings must never stop the assistant: the defaults are used.
    return DEFAULT_SETTINGS;
  }
}

export function saveSettings(store: Store, settings: Settings): void {
  store.setItem(KEY, JSON.stringify(settings));
}
