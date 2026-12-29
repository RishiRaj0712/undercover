import { useSyncExternalStore } from "react";
import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { QueuePage } from "./QueuePage";

const CLAIM_LINK = "#/claims/";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}

function page(hash: string) {
  if (hash === "#/instructions") return <InstructionsPage />;
  if (hash.startsWith(CLAIM_LINK)) {
    const claimId = hash.slice(CLAIM_LINK.length);
    return <ClaimPage key={claimId} claimId={claimId} />;
  }
  return <QueuePage />;
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const onInstructions = hash === "#/instructions";

  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <nav aria-label="Main">
          <a href="#/" aria-current={onInstructions ? undefined : "page"}>
            Claims
          </a>
          <a
            href="#/instructions"
            aria-current={onInstructions ? "page" : undefined}
          >
            Agent instructions
          </a>
        </nav>
      </header>
      <main>{page(hash)}</main>
    </>
  );
}
