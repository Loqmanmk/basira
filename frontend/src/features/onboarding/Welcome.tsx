import { useState } from "react";

import { Disc } from "../../design/Disc";
import { screen as words, spoken } from "../../i18n/fr";
import { useHold } from "../session/useHold";

/**
 * First visit only: the welcome, a sample alert, then a practice of the gesture that stops.
 * The person learns everything by ear and by hand before the first walk.
 */
export function Welcome({
  unlock,
  sayInOrder,
  say,
  feelSample,
  onDone,
}: {
  readonly unlock: () => void;
  readonly sayInOrder: (texts: readonly string[]) => void;
  readonly say: (text: string) => void;
  readonly feelSample: () => void;
  readonly onDone: () => void;
}) {
  const [step, setStep] = useState<"intro" | "practice">("intro");

  const listen = () => {
    unlock();
    sayInOrder([spoken.welcome, spoken.example, spoken.practiceStop]);
    feelSample();
    setStep("practice");
  };
  const intro = useHold(listen, null);
  const practice = useHold(
    () => {
      say(spoken.practiceStop);
    },
    () => {
      say(spoken.practiceDone);
      onDone();
    },
  );

  if (step === "intro") {
    return (
      <main className="screen">
        <h1 className="screen__title">{words.appName}</h1>
        <button
          type="button"
          className="screen__tap"
          aria-label={`${words.welcomeTitle} ${words.welcomeText} ${words.notACane} ${words.hearExample}`}
          {...intro.bind}
        >
          <p className="say" aria-hidden="true">
            {words.welcomeTitle}
            <br />
            {words.welcomeText}
          </p>
          <p className="hint" aria-hidden="true">
            {words.notACane}
          </p>
          <p className="say" aria-hidden="true">
            {words.hearExample}
          </p>
        </button>
      </main>
    );
  }

  return (
    <main className="screen">
      <h1 className="screen__title">{words.appName}</h1>
      <button
        type="button"
        className="screen__tap"
        aria-label={words.practiceHold}
        {...practice.bind}
      >
        <Disc
          shape={practice.holding ? "filling" : "ring"}
          label={words.stopping}
          progress={practice.progress}
        />
        <p className="hint" aria-hidden="true">
          {words.practiceHold}
        </p>
      </button>
    </main>
  );
}
