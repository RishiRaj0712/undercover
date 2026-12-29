import { loadInstructions } from "./api";
import { usePolling } from "./usePolling";

export function InstructionsPage() {
  const { data: text, error } = usePolling(loadInstructions);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        The exact text the UnderCover Agent reads before each claim, including
        the policy wording. Read only.
      </p>
      {error && <p role="alert">{error}</p>}
      {!text && !error && <p>Loading the instructions</p>}
      {text && <pre className="panel instructions">{text}</pre>}
    </>
  );
}
