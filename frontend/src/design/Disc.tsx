import type { CSSProperties } from "react";

export type DiscShape = "ring" | "full" | "filling" | "broken" | "square";

/**
 * The one memorable shape of Basira. Its form says the state before any word: an empty ring waits,
 * a full disc works, a broken ring is paused, a square needs a person.
 * It is only a picture: the screen reader hears the label of the button around it.
 */
export function Disc({
  shape,
  label,
  progress = 0,
}: {
  readonly shape: DiscShape;
  readonly label: string;
  readonly progress?: number;
}) {
  const style = { "--progress": progress } as CSSProperties;
  return (
    <div className={`disc disc--${shape}`} style={style} aria-hidden="true">
      {shape === "filling" ? <span>{label}</span> : label}
    </div>
  );
}
