import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { approval, claim, stubBackend, summary } from "./fixtures";

const CLAIM_PATH = "/api/claims/CLM-1001";

function open(hash: string) {
  window.location.hash = hash;
  render(<App />);
}

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("the queue", () => {
  it("lists the claims in order and counts each state", async () => {
    stubBackend({
      "/api/claims": [
        summary({ claim_id: "CLM-1001" }),
        summary({ claim_id: "CLM-1002", state: "in_progress" }),
        summary({ ...approval, claim_id: "CLM-1003" }),
        summary({ claim_id: "CLM-1004" }),
      ],
    });
    open("#/");
    const table = await screen.findByRole("table");
    const links = within(table).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "CLM-1001",
      "CLM-1002",
      "CLM-1003",
      "CLM-1004",
    ]);
    expect(links[0]?.getAttribute("href")).toBe("#/claims/CLM-1001");
    expect(within(table).getAllByText("$1,250.00")).toHaveLength(4);
    expect(within(table).getByText("Approve")).toBeDefined();
    const counts = screen.getAllByRole("definition");
    expect(counts.map((count) => count.textContent)).toEqual([
      "2",
      "1",
      "1",
      "0",
    ]);
  });

  it("updates without a refresh", async () => {
    vi.useFakeTimers();
    stubBackend({ "/api/claims": [summary({})] });
    open("#/");
    await act(() => vi.advanceTimersByTimeAsync(0));
    const row = () => within(screen.getByRole("table"));
    expect(row().getByText("Waiting")).toBeDefined();
    stubBackend({ "/api/claims": [summary({ state: "in_progress" })] });
    await act(() => vi.advanceTimersByTimeAsync(2000));
    expect(row().getByText("In progress")).toBeDefined();
  });
});

describe("a claim", () => {
  it("shows the claim, policy and history before a decision", async () => {
    stubBackend({ [CLAIM_PATH]: claim });
    open("#/claims/CLM-1001");
    expect(await screen.findByText(claim.story)).toBeDefined();
    expect(screen.getByText("Hotel")).toBeDefined();
    expect(screen.getByText("Total paid: $1,250.")).toBeDefined();
    expect(screen.getByText("Premium")).toBeDefined();
    expect(screen.getByText("Electronics plus")).toBeDefined();
    expect(screen.getByText("Jun 10, 2026 to Jun 18, 2026")).toBeDefined();
    expect(screen.getByText("CLM-0412")).toBeDefined();
    expect(screen.getByText("No decision yet.")).toBeDefined();
  });

  it("shows a decision whose payment is blocked", async () => {
    stubBackend({ [CLAIM_PATH]: approval });
    open("#/claims/CLM-1001");
    expect(await screen.findByText("Approve")).toBeDefined();
    expect(
      screen.getByText("The delay passed the waiting period."),
    ).toBeDefined();
    expect(screen.getByText("3. Trip Delay")).toBeDefined();
    expect(screen.getByText("Blocked until a handler signs off")).toBeDefined();
  });

  it("says when an approved claim is not paid", async () => {
    stubBackend({ [CLAIM_PATH]: { ...approval, state: "decided" } });
    open("#/claims/CLM-1001");
    expect(await screen.findByText("Not paid")).toBeDefined();
  });

  it("shows who signed off and what was paid", async () => {
    stubBackend({
      [CLAIM_PATH]: {
        ...approval,
        state: "decided",
        sign_off: {
          handler_id: "HND-01",
          handler_name: "Dana Whitfield",
          signed_off_at: "2026-12-29T10:05:00+00:00",
        },
        payment: { amount: 1250, paid_at: "2026-12-29T10:05:00+00:00" },
      },
    });
    open("#/claims/CLM-1001");
    expect(await screen.findByText(/^Dana Whitfield, Dec 29/)).toBeDefined();
    expect(screen.getByText(/^\$1,250\.00 paid on Dec 29/)).toBeDefined();
  });

  it("says when a claim is not found", async () => {
    stubBackend({});
    open("#/claims/CLM-9999");
    expect(await screen.findByText("That was not found.")).toBeDefined();
  });
});

describe("the instructions", () => {
  it("shows the text with no way to edit it", async () => {
    stubBackend({ "/api/instructions": { text: "You are the agent." } });
    open("#/instructions");
    expect(await screen.findByText("You are the agent.")).toBeDefined();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

it.each(["#/", "#/claims/CLM-1001", "#/instructions"])(
  "says when the backend is down on %s",
  async (hash) => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    open(hash);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("can't be reached");
  },
);
