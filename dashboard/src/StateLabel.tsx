import { STATE_NAMES } from "./format";
import type { State } from "./types";

export function StateLabel({ state }: Readonly<{ state: State }>) {
  return <span className={`state ${state}`}>{STATE_NAMES[state]}</span>;
}
