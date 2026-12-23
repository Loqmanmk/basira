import { Disc, type DiscShape } from "../../design/Disc";
import { errors, screen as words } from "../../i18n/fr";
import type { SessionState } from "./machine";
import { useHold } from "./useHold";

interface View {
  readonly title: string;
  readonly shape: DiscShape;
  readonly disc: string;
  readonly say: string | null;
  readonly hint: string;
  /** What TalkBack reads: the whole state and what a touch does. */
  readonly label: string;
}

const WORKING: ReadonlySet<SessionState["kind"]> = new Set([
  "connecting",
  "active",
  "reconnecting",
]);

export function isWorking(state: SessionState): boolean {
  return WORKING.has(state.kind) || state.kind === "requestingCamera";
}

function viewOf(state: SessionState, lastPhrase: string | null): View {
  switch (state.kind) {
    case "idle":
      return {
        title: words.ready,
        shape: "ring",
        disc: words.start,
        say: null,
        hint: words.touchAnywhere,
        label: `${words.start} l'assistance. ${words.touchAnywhere}.`,
      };
    case "requestingCamera":
      return {
        title: words.camera,
        shape: "ring",
        disc: words.camera,
        say: null,
        hint: words.holdToStop,
        label: `Ouverture de la caméra. ${words.holdToStop}.`,
      };
    case "connecting":
      return {
        title: words.connecting,
        shape: "ring",
        disc: words.connecting,
        say: null,
        hint: words.holdToStop,
        label: `Connexion en cours. ${words.holdToStop}.`,
      };
    case "active":
      return {
        title: words.activeTitle,
        shape: "full",
        disc: words.active,
        say: lastPhrase,
        hint: words.holdToStop,
        label: `${words.activeTitle}. Touchez pour entendre l'état. ${words.holdToStop}.`,
      };
    case "reconnecting": {
      const problem = state.laptopFound ? words.lost : words.notFound;
      return {
        title: words.pausedTitle,
        shape: "broken",
        disc: words.paused,
        say: problem,
        hint: words.retrying,
        label: `${problem}. Assistance en pause. ${words.holdToStop}.`,
      };
    }
    case "error": {
      const error = errors[state.reason];
      return {
        title: words.problem,
        shape: "square",
        disc: error.title,
        say: error.detail,
        hint: error.action ?? "",
        label: `${error.title}. ${error.detail} ${error.action ?? ""}`.trim(),
      };
    }
  }
}

export function MainScreen({
  state,
  lastPhrase,
  onTap,
  onStop,
  onSettings,
}: {
  readonly state: SessionState;
  readonly lastPhrase: string | null;
  readonly onTap: () => void;
  readonly onStop: () => void;
  readonly onSettings: () => void;
}) {
  const working = WORKING.has(state.kind) || state.kind === "requestingCamera";
  const hold = useHold(onTap, working ? onStop : null);
  const view = viewOf(state, lastPhrase);
  const shape: DiscShape = hold.holding ? "filling" : view.shape;
  const say = hold.holding ? null : view.say;
  const hint = hold.holding ? words.keepHolding : view.hint;

  return (
    <main className="screen">
      <h1 className="screen__title">{view.title}</h1>
      <button type="button" className="screen__tap" aria-label={view.label} {...hold.bind}>
        <Disc
          shape={shape}
          label={hold.holding ? words.stopping : view.disc}
          progress={hold.progress}
        />
        {say !== null && (
          <p
            className="say"
            aria-hidden="true"
            style={state.kind === "reconnecting" ? { color: "var(--coral)" } : undefined}
          >
            {say}
          </p>
        )}
        {hint !== "" && (
          <p className="hint" aria-hidden="true">
            {hint}
          </p>
        )}
      </button>
      <div className="screen__foot">
        {state.kind === "idle" && (
          <button type="button" className="link" onClick={onSettings}>
            {words.settings}
          </button>
        )}
        {working && (
          <button type="button" className="link" onClick={onStop}>
            Arrêter l&apos;assistance
          </button>
        )}
      </div>
    </main>
  );
}
