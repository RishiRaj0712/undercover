import { useEffect, useState } from "react";

const INTERVAL_MS = 2000;

/** Loads now and every 2 seconds. Pass a stable function. */
export function usePolling<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const next = await load();
        if (!active) return;
        setData(next);
        setError(undefined);
      } catch (problem) {
        if (!active) return;
        setError((problem as Error).message);
      }
      timer = setTimeout(() => void poll(), INTERVAL_MS);
    }

    void poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [load]);

  return { data, error };
}
