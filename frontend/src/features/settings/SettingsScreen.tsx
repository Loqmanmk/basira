import { screen as words } from "../../i18n/fr";
import type { Settings } from "./settings";

const RATES = [
  ["slow", words.slow],
  ["normal", words.normal],
  ["fast", words.fast],
] as const;

/** Three choices only, each a large target readable by TalkBack. */
export function SettingsScreen({
  settings,
  onChange,
  onReplayWelcome,
  onBack,
}: {
  readonly settings: Settings;
  readonly onChange: (settings: Settings) => void;
  readonly onReplayWelcome: () => void;
  readonly onBack: () => void;
}) {
  return (
    <main className="screen">
      <h1 className="screen__title">{words.settings}</h1>
      <div className="settings">
        <fieldset className="choices">
          <legend>{words.voiceSpeed}</legend>
          {RATES.map(([rate, label]) => (
            <label key={rate} className="choice">
              <input
                type="radio"
                name="voice-rate"
                value={rate}
                checked={settings.voiceRate === rate}
                onChange={() => {
                  onChange({ ...settings, voiceRate: rate });
                }}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <button
          type="button"
          role="switch"
          className="toggle"
          aria-checked={settings.vibration}
          onClick={() => {
            onChange({ ...settings, vibration: !settings.vibration });
          }}
        >
          {words.vibration}
          <span className="toggle__state" aria-hidden="true">
            {settings.vibration ? "Oui" : "Non"}
          </span>
        </button>
        <button type="button" className="wide" onClick={onReplayWelcome}>
          {words.replayWelcome}
        </button>
      </div>
      <button type="button" className="wide" onClick={onBack}>
        {words.back}
      </button>
    </main>
  );
}
