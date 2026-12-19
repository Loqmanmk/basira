import { useEffect, useState } from "react";

import { spoken } from "./i18n/fr";
import { Welcome } from "./features/onboarding/Welcome";
import type { SessionState } from "./features/session/machine";
import { isWorking, MainScreen } from "./features/session/MainScreen";
import { loadSettings, saveSettings, type Settings } from "./features/settings/settings";
import { SettingsScreen } from "./features/settings/SettingsScreen";

export interface AssistantControls {
  start(): void;
  stop(): void;
  tap(): void;
}

/** Everything that touches the phone, built once in main.tsx, and faked in the tests. */
export interface AppServices {
  readonly say: (text: string) => void;
  readonly sayInOrder: (texts: readonly string[], onDone?: () => void) => void;
  /** Sound and vibration are allowed only after a touch. */
  readonly unlock: () => void;
  /** The vibration of an urgent alert, during the welcome. */
  readonly feelSample: () => void;
  readonly setVoiceRate: (rate: Settings["voiceRate"]) => void;
  readonly keepScreenOn: (on: boolean) => void;
  readonly store: {
    getItem(key: string): string | null;
    setItem(key: string, value: string): void;
  };
  createAssistant(
    onChange: (state: SessionState) => void,
    onPhrase: (phrase: string) => void,
  ): AssistantControls;
}

type View = "welcome" | "main" | "settings";

export function App({ services }: { readonly services: AppServices }) {
  const [settings, setSettings] = useState(() => loadSettings(services.store));
  const [view, setView] = useState<View>(() => (settings.welcomed ? "main" : "welcome"));
  const [session, setSession] = useState<SessionState>({ kind: "idle", hasToken: true });
  const [lastPhrase, setLastPhrase] = useState<string | null>(null);
  const [assistant] = useState(() => services.createAssistant(setSession, setLastPhrase));
  const [cameraExplained, setCameraExplained] = useState(false);
  const working = isWorking(session);

  useEffect(() => {
    services.keepScreenOn(working);
  }, [services, working]);

  useEffect(() => {
    services.setVoiceRate(settings.voiceRate);
  }, [services, settings.voiceRate]);

  const update = (next: Settings) => {
    setSettings(next);
    saveSettings(services.store, next);
  };

  if (view === "welcome") {
    return (
      <Welcome
        unlock={services.unlock}
        sayInOrder={services.sayInOrder}
        say={services.say}
        feelSample={services.feelSample}
        onDone={() => {
          update({ ...settings, welcomed: true });
          setView("main");
        }}
      />
    );
  }

  if (view === "settings") {
    return (
      <SettingsScreen
        settings={settings}
        onChange={update}
        onReplayWelcome={() => {
          setView("welcome");
        }}
        onBack={() => {
          setView("main");
        }}
      />
    );
  }

  return (
    <MainScreen
      state={session}
      lastPhrase={lastPhrase}
      onTap={() => {
        services.unlock();
        if (working) {
          assistant.tap();
          return;
        }
        if (!cameraExplained) {
          // Explained before the phone asks for the camera, once per visit.
          services.say(spoken.camera);
          setCameraExplained(true);
        }
        setLastPhrase(null);
        assistant.start();
      }}
      onStop={() => {
        assistant.stop();
      }}
      onSettings={() => {
        setView("settings");
      }}
    />
  );
}
