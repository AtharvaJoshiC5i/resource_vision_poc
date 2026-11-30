import { useCallback, useSyncExternalStore } from "react";

import { remPx } from "../lib/viewport";

function subscribe(notify: () => void) {
  window.addEventListener("resize", notify);
  return () => window.removeEventListener("resize", notify);
}

/** `remPx` for render code: components using it redraw when a resize changes the root font size. */
export function useRemPx(): (px: number) => number {
  // The snapshot is the scaled value of a large probe, so it changes whenever the root size does.
  const scale = useSyncExternalStore(
    subscribe,
    () => remPx(1600),
    () => 1600,
  );
  return useCallback((px: number) => Math.round((px * scale) / 1600), [scale]);
}
