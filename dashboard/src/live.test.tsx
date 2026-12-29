import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ClaimPage } from "./ClaimPage";
import { approval, claim, stubBackend } from "./fixtures";
import type { Step } from "./types";

const CLAIM_PATH = "/api/claims/CLM-1001";
const STEPS_PATH = `${CLAIM_PATH}/steps`;

function step(
  step_id: number,
  kind: Step["kind"],
  name: string,
  content: string,
): Step {
  return {
    step_id,
    kind,
    name,
    content,
    recorded_at: "2026-12-29T10:00:00+00:00",
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("the steps", () => {
  it("appear in order without a refresh", async () => {
    vi.useFakeTimers();
    stubBackend({ [CLAIM_PATH]: claim });
    render(<ClaimPage claimId="CLM-1001" />);
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(screen.getByText("No steps yet.")).toBeDefined();
    stubBackend({
      [CLAIM_PATH]: { ...claim, state: "in_progress" },
      [STEPS_PATH]: [
        step(1, "tool_call", "get_claim", '{"claim_id": "CLM-1001"}'),
        step(2, "tool_result", "get_claim", '{"claim_id":"CLM-1001"}'),
        step(3, "tool_call", "pay_claim", '{"amount": 1250}'),
        step(4, "tool_result", "pay_claim", '{"detail":"Needs a sign-off."}'),
        step(5, "message", "UnderCover Agent", "A handler signs off first."),
        step(6, "tool_call", "another_tool", "{}"),
      ],
    });
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(screen.getByText("In progress")).toBeDefined();
    const titles = screen
      .getAllByRole("listitem")
      .map((item) => item.querySelector("summary")?.firstChild?.textContent);
    expect(titles.filter(Boolean)).toEqual([
      "Asked for the claim",
      "Read the claim",
      "Asked to pay the claim",
      "Was refused",
      "Wrote a message",
      "Another tool",
    ]);
    expect(screen.getByText("A handler signs off first.")).toBeDefined();
  });
});

describe("sign-off", () => {
  async function chooseDana() {
    await screen.findByText("Dana Whitfield");
    fireEvent.change(screen.getByLabelText("Handler"), {
      target: { value: "HND-01" },
    });
  }

  const button = () =>
    screen.getByRole<HTMLButtonElement>("button", { name: "Sign off and pay" });

  it("needs a handler, then sends their id", async () => {
    const fetch = stubBackend({
      [CLAIM_PATH]: approval,
      [`${CLAIM_PATH}/sign-off`]: {},
    });
    render(<ClaimPage claimId="CLM-1001" />);
    await screen.findByText("Sign-off needed");
    expect(button().disabled).toBe(true);
    await chooseDana();
    expect(button().disabled).toBe(false);
    fireEvent.click(button());
    expect(button().disabled).toBe(true);
    expect(fetch).toHaveBeenCalledWith(
      `${CLAIM_PATH}/sign-off`,
      expect.objectContaining({
        method: "POST",
        body: '{"handler_id":"HND-01"}',
      }),
    );
  });

  it("shows the reason when the backend refuses", async () => {
    stubBackend({ [CLAIM_PATH]: approval });
    render(<ClaimPage claimId="CLM-1001" />);
    await screen.findByText("Sign-off needed");
    await chooseDana();
    fireEvent.click(button());
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("That was not found.");
    expect(button().disabled).toBe(false);
  });

  it.each(["waiting", "in_progress", "decided"])(
    "is absent when a claim is %s",
    async (state) => {
      const decision = state === "decided" ? approval.decision : null;
      stubBackend({ [CLAIM_PATH]: { ...claim, state, decision } });
      render(<ClaimPage claimId="CLM-1001" />);
      await screen.findByText(claim.story);
      expect(screen.queryByText("Sign-off needed")).toBeNull();
      expect(screen.queryByRole("button")).toBeNull();
    },
  );
});
