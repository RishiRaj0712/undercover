import { useState } from "react";
import { loadHandlers, signOff } from "./api";
import { money } from "./format";
import { usePolling } from "./usePolling";

export function SignOff({
  claimId,
  payout,
}: Readonly<{ claimId: string; payout: number }>) {
  const { data: handlers = [], error: loadError } = usePolling(loadHandlers);
  const [handlerId, setHandlerId] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string>();

  async function submit() {
    setSending(true);
    setError(undefined);
    try {
      await signOff(claimId, handlerId);
    } catch (problem) {
      setError((problem as Error).message);
      setSending(false);
    }
  }

  return (
    <section className="panel">
      <h2>Sign-off needed</h2>
      <p>
        This payout of <span className="mono">{money(payout)}</span> is over the
        limit. It is paid when a handler signs off.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label htmlFor="handler">Handler</label>
        <select
          id="handler"
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose your name</option>
          {handlers.map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
        </select>
        <button type="submit" disabled={!handlerId || sending}>
          Sign off and pay
        </button>
      </form>
      {(error ?? loadError) && <p role="alert">{error ?? loadError}</p>}
    </section>
  );
}
