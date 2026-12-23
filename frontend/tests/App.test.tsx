import { act, fireEvent, render, screen } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { App, type AppServices, type AssistantControls } from "../src/App";
import type { SessionState } from "../src/features/session/machine";

class FakeAssistant implements AssistantControls {
  started = 0;
  stopped = 0;
  tapped = 0;
  constructor(private readonly onChange: (state: SessionState) => void) {}
  start(): void {
    this.started += 1;
  }
  stop(): void {
    this.stopped += 1;
  }
  tap(): void {
    this.tapped += 1;
  }
  show(state: SessionState): void {
    act(() => {
      this.onChange(state);
    });
  }
}

function services(welcomed: boolean) {
  const storage = new Map<string, string>();
  if (welcomed) {
    storage.set(
      "basira.settings",
      JSON.stringify({ voiceRate: "normal", vibration: true, welcomed: true }),
    );
  }
  const spoken: string[] = [];
  let assistant: FakeAssistant | null = null;
  const screenOn: boolean[] = [];
  const fake: AppServices = {
    say: (text) => spoken.push(text),
    sayInOrder: (texts, onDone) => {
      spoken.push(...texts);
      onDone?.();
    },
    unlock: vi.fn(),
    feelSample: vi.fn(),
    setVoiceRate: vi.fn(),
    keepScreenOn: (on) => screenOn.push(on),
    store: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
    },
    createAssistant: (onChange) => {
      assistant = new FakeAssistant(onChange);
      return assistant;
    },
  };
  return {
    fake,
    spoken,
    storage,
    screenOn,
    assistant: () => {
      if (assistant === null) throw new Error("no assistant yet");
      return assistant;
    },
  };
}

async function expectNoAccessibilityProblem(): Promise<void> {
  // Contrast cannot be computed without a real screen: it is measured in docs/ux.md.
  const result = await axe.run(document.body, { rules: { "color-contrast": { enabled: false } } });
  expect(result.violations.map((violation) => violation.id)).toEqual([]);
}

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("first visit: welcome and practice", () => {
  test("says that Basira does not replace a cane", () => {
    render(<App services={services(false).fake} />);

    expect(screen.getByText("Je ne remplace pas votre canne.")).toBeInTheDocument();
  });

  test("one touch plays the welcome and a sample alert, then the practice of stopping", () => {
    const world = services(false);
    render(<App services={world.fake} />);

    fireEvent.pointerDown(screen.getByRole("button"));
    fireEvent.pointerUp(screen.getByRole("button"));

    expect(world.fake.unlock).toHaveBeenCalled();
    expect(world.spoken[0]).toContain("Je ne remplace pas votre canne");
    expect(world.spoken).toContain("Exemple : Voiture à gauche, 4 mètres.");
    expect(world.fake.feelSample).toHaveBeenCalled();
    expect(world.spoken.at(-1)).toContain("gardez un doigt sur l'écran");
  });

  test("holding a finger ends the practice and remembers it", () => {
    const world = services(false);
    render(<App services={world.fake} />);
    const button = screen.getByRole("button");
    fireEvent.pointerDown(button);
    fireEvent.pointerUp(button);

    fireEvent.pointerDown(screen.getByRole("button"));
    act(() => {
      vi.advanceTimersByTime(1100);
    });

    expect(world.spoken.at(-1)).toContain("Bravo");
    expect(JSON.parse(world.storage.get("basira.settings") ?? "{}")).toMatchObject({
      welcomed: true,
    });
    expect(screen.getByRole("button", { name: /Démarrer l'assistance/ })).toBeInTheDocument();
  });

  test("has no accessibility problem", async () => {
    vi.useRealTimers();
    render(<App services={services(false).fake} />);

    await expectNoAccessibilityProblem();
  });
});

describe("the main screen", () => {
  test("one touch starts the assistance", () => {
    const world = services(true);
    render(<App services={world.fake} />);

    fireEvent.pointerDown(screen.getByRole("button", { name: /Démarrer/ }));
    fireEvent.pointerUp(screen.getByRole("button", { name: /Démarrer/ }));

    expect(world.assistant().started).toBe(1);
  });

  test("while working, one touch asks the state and a held finger stops", () => {
    const world = services(true);
    render(<App services={world.fake} />);
    world.assistant().show({ kind: "active", hasToken: true, distancesCalibrated: true });
    const button = screen.getByRole("button", { name: /Assistance active/ });

    fireEvent.pointerDown(button);
    fireEvent.pointerUp(button);
    expect(world.assistant().tapped).toBe(1);

    fireEvent.pointerDown(button);
    act(() => {
      vi.advanceTimersByTime(600);
    });
    fireEvent.pointerUp(button);
    expect(world.assistant().stopped).toBe(0);

    fireEvent.pointerDown(button);
    act(() => {
      vi.advanceTimersByTime(1100);
    });
    expect(world.assistant().stopped).toBe(1);
  });

  test("the screen stays on only while the assistance works", () => {
    const world = services(true);
    render(<App services={world.fake} />);

    world.assistant().show({ kind: "active", hasToken: true, distancesCalibrated: true });
    world.assistant().show({ kind: "idle", hasToken: true });

    expect(world.screenOn).toEqual([false, true, false]);
  });

  test.each<[SessionState, RegExp, string]>([
    [{ kind: "idle", hasToken: true }, /Démarrer l'assistance/, "disc--ring"],
    [
      { kind: "active", hasToken: true, distancesCalibrated: true },
      /Assistance active/,
      "disc--full",
    ],
    [
      { kind: "reconnecting", hasToken: true, laptopFound: true },
      /Connexion perdue/,
      "disc--broken",
    ],
    [
      { kind: "reconnecting", hasToken: true, laptopFound: false },
      /Ordinateur introuvable/,
      "disc--broken",
    ],
    [{ kind: "error", hasToken: true, reason: "cameraRefused" }, /Caméra refusée/, "disc--square"],
  ])("each state has its shape and its words", (state, name, shape) => {
    const world = services(true);
    const { container } = render(<App services={world.fake} />);

    world.assistant().show(state);

    expect(screen.getByRole("button", { name })).toBeInTheDocument();
    expect(container.querySelector(`.${shape}`)).not.toBeNull();
  });

  test("a helper or TalkBack can also stop with a normal button", () => {
    const world = services(true);
    render(<App services={world.fake} />);
    world.assistant().show({ kind: "active", hasToken: true, distancesCalibrated: true });

    fireEvent.click(screen.getByRole("button", { name: "Arrêter l'assistance" }));

    expect(world.assistant().stopped).toBe(1);
  });

  test.each<SessionState>([
    { kind: "idle", hasToken: true },
    { kind: "active", hasToken: true, distancesCalibrated: true },
    { kind: "error", hasToken: true, reason: "busy" },
  ])("has no accessibility problem in state %o", async (state) => {
    vi.useRealTimers();
    const world = services(true);
    render(<App services={world.fake} />);
    world.assistant().show(state);

    await expectNoAccessibilityProblem();
  });
});

describe("settings", () => {
  test("the voice speed is saved and applied", () => {
    const world = services(true);
    render(<App services={world.fake} />);

    fireEvent.click(screen.getByRole("button", { name: "Réglages" }));
    fireEvent.click(screen.getByRole("radio", { name: "Rapide" }));

    expect(world.fake.setVoiceRate).toHaveBeenLastCalledWith("fast");
    expect(JSON.parse(world.storage.get("basira.settings") ?? "{}")).toMatchObject({
      voiceRate: "fast",
    });
  });

  test("has no accessibility problem", async () => {
    vi.useRealTimers();
    render(<App services={services(true).fake} />);
    fireEvent.click(screen.getByRole("button", { name: "Réglages" }));

    await expectNoAccessibilityProblem();
  });
});
