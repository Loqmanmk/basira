/** The only place where the real phone parts are built and connected to the screens. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App, type AppServices } from "./App";
import "./design/tokens.css";
import "./design/screen.css";
import { BrowserFeedback } from "./features/alerts/feedback";
import { phraseOf } from "./features/alerts/phrases";
import { VOICE_RATES, WebSpeechSpeaker } from "./features/alerts/speech";
import { VoiceQueue } from "./features/alerts/voiceQueue";
import { BrowserCamera, ScreenKeeper, watchGravity } from "./features/camera/camera";
import { Assistant } from "./features/session/assistant";
import type { DistanceWords } from "./services/protocol";
import { loadSettings } from "./features/settings/settings";
import { readPairingCode, rememberCode, socketAddress } from "./services/pairing";
import { openConnection } from "./services/socket";

/** A waiting phrase older than this describes the past: it is dropped. */
const MAX_WAIT_MS = 2000;

const store = window.localStorage;
const token = rememberCode(store, readPairingCode(window.location, window.history));

window.addEventListener("hashchange", () => {
  // The app was already open when a new code was scanned: start again with it.
  if (rememberCode(store, readPairingCode(window.location, window.history)) !== token) {
    window.location.reload();
  }
});

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/service-worker.js").catch((error: unknown) => {
    // The app works without it: only the opening with the laptop off is lost.
    console.warn("offline start is not available", error);
  });
}

const speaker = new WebSpeechSpeaker(
  window.speechSynthesis,
  VOICE_RATES[loadSettings(store).voiceRate],
);
const voice = new VoiceQueue(speaker, () => Date.now(), { maxWaitMs: MAX_WAIT_MS });
const feedback = new BrowserFeedback(() => loadSettings(store).vibration);
const screenKeeper = new ScreenKeeper();
const gravity = watchGravity();

const services: AppServices = {
  say: (text) => {
    voice.say(text, "interrupt");
  },
  sayInOrder: (texts, onDone) => {
    // The welcome is said whole, one phrase after the other.
    voice.silence();
    const next = (index: number) => {
      const text = texts[index];
      if (text === undefined) {
        onDone?.();
        return;
      }
      speaker.speak(text, () => {
        next(index + 1);
      });
    };
    next(0);
  },
  unlock: () => {
    feedback.unlock();
  },
  feelSample: () => {
    feedback.alert({ object: "car", level: "urgent", zone: "left", distanceM: 4 });
  },
  setVoiceRate: (rate) => {
    speaker.setRate(VOICE_RATES[rate]);
  },
  keepScreenOn: (on) => {
    screenKeeper.keepOn(on);
  },
  store,
  createAssistant: (onChange, onPhrase) => {
    let distances: DistanceWords = "none";
    return new Assistant({
      token,
      camera: new BrowserCamera(),
      connect: (handlers) => openConnection(socketAddress(window.location), token ?? "", handlers),
      voice,
      feedback: {
        cue: (kind) => {
          feedback.cue(kind);
        },
        alert: (alert) => {
          feedback.alert(alert);
          onPhrase(phraseOf(alert, distances));
        },
      },
      gravity,
      onChange: (state) => {
        distances = state.kind === "active" ? state.distances : "none";
        onChange(state);
      },
    });
  },
};

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Missing #root element in index.html");
}

createRoot(container).render(
  <StrictMode>
    <App services={services} />
  </StrictMode>,
);
