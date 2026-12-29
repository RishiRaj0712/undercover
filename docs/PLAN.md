# Plan: the claims pilot

The UnderCover Agent works the 25 claims in the queue from the policy wording. The backend holds the records and enforces the rules. Handlers watch the work and sign off large payouts in the dashboard.

How the parts connect:

1. The backend loads `data/` into SQLite and serves it as an API.
2. You run `uv run -m agent`. The agent reads each claim through the API, decides it, and pays it if it can.
3. The agent sends each step it takes to the backend as it works.
4. The dashboard reads the same API every 2 seconds, so a handler sees the steps and the decision arrive.
5. A payout over $1,000 stops at the backend until a handler signs off in the dashboard.

## Decisions for you

Each has a default that I build unless you say otherwise.

1. **Rejecting an over-limit approval.** The spec only describes signing off. Default: no reject button, so a claim the handler disagrees with stays waiting for sign-off.
2. **Who pays after sign-off.** Default: signing off also pays, in one step, so a claim can't be left signed off and unpaid.
3. **Referred claims.** The spec has four states and none is "referred". Default: the state is decided and the decision shows as "Refer".
4. **Starting the agent.** Default: from the command line only, as `AGENTS.md` describes. The dashboard has no run button.
5. **Branch.** Default: one commit per phase on `main`, your current branch. I never push.

## Design

### The four states

The backend works out a claim's state from its records each time. It isn't stored, so it can't disagree with them.

- **Waiting**: the agent hasn't started it
- **In progress**: started, with no decision yet
- **Waiting for sign-off**: approved for more than $1,000, with no sign-off
- **Decided**: every other claim with a decision

### The database

SQLite through Python's `sqlite3`, in `backend/undercover.db`, which git ignores. Business records are kept as JSON in the shape `data/` has them. What the pilot adds gets proper columns:

- `claims`: claim id, queue position, record, thread id, started at
- `policies`, `customers`, `handlers`, `company`: id and record
- `steps`: claim id, thread id, kind, name, content, time
- `decisions`: claim id, decision, payout, reason, policy section, time
- `sign_offs`: claim id, handler id, time
- `payments`: claim id, amount, time

The claim id is the primary key of `decisions`, `sign_offs` and `payments`, so the database itself refuses a second payment.

### The API

Reading:

- `list_claims`: `GET /api/claims`
- `get_claim`: `GET /api/claims/{claim_id}`, with its state, decision, sign-off and payment
- `get_policy`: `GET /api/policies/{policy_id}`
- `get_claim_history`: `GET /api/customers/{customer_id}/claims`
- `list_steps`: `GET /api/claims/{claim_id}/steps`
- `list_handlers`: `GET /api/handlers`
- `get_instructions`: `GET /api/instructions`

Changing:

- `start_claim`: `POST /api/claims/{claim_id}/start` with `thread_id`
- `record_step`: `POST /api/claims/{claim_id}/steps` with `kind`, `name`, `content`
- `decide_claim`: `POST /api/claims/{claim_id}/decision` with `decision`, `payout`, `reason`, `policy_section`
- `pay_claim`: `POST /api/claims/{claim_id}/payment` with `amount`
- `sign_off_claim`: `POST /api/claims/{claim_id}/sign-off` with `handler_id`

An unknown id returns 404, a badly formed request 422, and a request that breaks a rule 409 with a plain sentence saying why.

## Phase 1: Records and reading

**Builds:** the database, the data load and the seven reading operations.

**Why first:** the agent and the dashboard both depend on these, and they can be checked without a model.

Files:

- `backend/db.py`: the tables, `connect()`, and `seed()`, which loads the data
- `backend/models.py`: the Pydantic request and response models
- `backend/main.py`: the routes; the health route stays
- `backend/seed.py`: the command `uv run -m backend.seed`
- `backend/instructions.md`: the agent's instructions, drafted in Phase 3
- `backend/tests/`: tests, each with its own temporary database

Work:

1. Load six files by name: `claims.json`, `policies.json`, `customers.json`, `handlers.json`, `company.json` and `policy_wording.md`. Nothing scans the folder, so `data/evals/` can't be picked up by accident.
2. Create the database when the backend starts and none exists. `seed` drops and refills the tables rather than deleting the file, which Windows refuses while the backend is running.
3. Read the database path from `DATABASE_PATH`, so tests can use another file.
4. Keep the queue in the order of `claims.json`.
5. Return only earlier claims from `get_claim_history`. Email, phone, address and date of birth are never sent.
6. Return `instructions.md` followed by the policy wording from `get_instructions`.

Success criteria:

- [x] `GET /api/claims` returns 25 claims, `CLM-1001` to `CLM-1025` in order, all waiting
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents and $420.00 claimed
- [x] `GET /api/claims/CLM-9999` returns 404
- [x] `GET /api/policies/POL-2001` returns the Premium plan and the Rome trip
- [x] The history for `CUS-3001` lists `CLM-0412` and has no contact details
- [x] `GET /api/instructions` contains the full policy wording
- [x] After `uv run -m backend.seed`, a changed database is back to 25 waiting claims
- [x] A test shows that no response contains a claim from `data/evals/` or `data/security/`, by checking the claim ids served are exactly the 25 in the queue
- [x] A test goes through every operation and finds an `operation_id`, a one-line docstring and no optional inputs

## Phase 2: Decisions, payments and sign-off

**Builds:** the five changing operations and the rules behind them.

**Why before the agent:** the $1,000 rule has to hold whatever the agent does, so it's built and tested on its own first.

Files: `backend/rules.py` for the state and the payment rules, `backend/main.py`, `backend/tests/`.

Rules:

1. `start_claim` works on a waiting claim, or one in progress whose run was interrupted. Starting again clears the old steps. A claim with a decision returns 409.
2. `record_step` needs a started claim. It still works after the decision, as the payment and the closing message come later.
3. `decide_claim` needs a claim in progress, and a claim is decided once. An approval needs a payout above zero; a decline or a referral needs a payout of zero.
4. `pay_claim` checks, in order: the claim is approved, it isn't already paid, the amount equals the approved payout, and a payout over the limit has a sign-off.
5. `sign_off_claim` needs a claim waiting for sign-off and a known handler. It saves the sign-off and the payment together, using the same checks as `pay_claim`.
6. The limit comes from `payout_approval_limit` in `company.json`, not from the code.

Success criteria:

- [x] A test takes a claim through start, steps, a $420.00 approval and payment, and checks the state after each
- [x] A payout of exactly $1,000.00 is paid without sign-off
- [x] A payout of $1,000.01 returns 409 on payment, saves no payment, and leaves the claim waiting for sign-off
- [x] After sign-off that claim is decided and paid once, with the handler and the time saved
- [x] Payment returns 409 for a wrong amount, a second payment, and a declined, referred or undecided claim
- [x] Sign-off returns 409 for a claim that doesn't need it, and 404 for an unknown handler
- [x] An approval of $0 and a decline of $50 both return 422
- [x] A second decision on the same claim returns 409
- [x] The blocked payment and the sign-off also work with real requests to the running backend

## Phase 3: The agent

**Builds:** the agent, its instructions and its commands.

**Why this approach:** `create_agent` runs the loop of model and tools, so our code is the tools, the instructions and the step recording.

Files:

- `agent/main.py`: the model, the tools and `run(claim_id, thread_id)`
- `agent/__main__.py`: the two commands
- `agent/tests/test_agent.py`: tests with the stub model
- `backend/instructions.md`

Tools:

- `get_claim(claim_id)`
- `get_policy(policy_id)`
- `get_claim_history(customer_id)`
- `decide_claim(claim_id, decision, payout, reason, policy_section)`
- `pay_claim(claim_id, amount)`

The agent has no tool for sign-off. If the backend refuses a request, the tool gives the model the reason as text so that it can correct itself.

What `run` does:

1. Starts the claim with the thread id.
2. Fetches the instructions from the backend.
3. Runs the agent and posts each step as it happens: a tool call, a tool result or a message.
4. Returns the agent's closing message.

Commands:

- `uv run -m agent` works every waiting claim in queue order
- `uv run -m agent CLM-1001` works one claim
- Each run gets a new thread id, and prints one line per claim with the decision and payout, or "no decision"

Draft of the instructions, for your review:

> You are the UnderCover Agent. You decide travel insurance claims using the policy wording below.
>
> 1. Read the claim, the policy and the customer's claim history.
> 2. Check that the incident falls in the covered trip and that the claim was filed in time.
> 3. Find the benefit that applies. Check its conditions and exclusions, the general exclusions and any add-ons on the policy.
> 4. Check that the documents the wording asks for are attached and agree with the story.
> 5. Choose one decision. Approve when the wording covers all or part of the claim. Decline when the wording rules it out. Refer when it needs a person's judgment or more information.
> 6. If you approve, work out the payout as section 10 describes. Write out each step before you record the decision.
> 7. Record the decision once, with a reason of two or three sentences and the section of the policy it rests on. The payout is 0 unless you approve.
> 8. If you approved $1,000 or less, pay exactly that amount. If you approved more, stop: a handler signs off first.

Success criteria:

- [x] Stub-model tests cover an approval that pays, a decline and a referral
- [x] In a stub-model test the agent tries to pay an over-limit claim: the payment is refused, the model gets the reason, and no payment is saved
- [x] A test shows the steps saved in order under the run's thread id
- [x] A test shows the no-argument command works only waiting claims, in queue order
- [x] A test shows the agent's tools are exactly the five above
- [x] `uv run -m agent CLM-1001` with the real model records a decision, a reason of two or three sentences and a policy section (checked with `MODEL_NAME=openrouter/free`)

## Phase 4: The dashboard

**Builds:** the queue, claim and instructions pages.

**Why this approach:** three pages don't need a routing library, so links such as `#/claims/CLM-1001` choose the page. No new packages.

Files in `dashboard/src/`:

- `types.ts` and `api.ts`: the API's types and calls
- `usePolling.ts`: fetches now and every 2 seconds
- `App.tsx`: the header, the links and the page choice
- `QueuePage.tsx`, `ClaimPage.tsx`, `InstructionsPage.tsx`, `StateLabel.tsx`
- `styles.css`: the brand's colors and fonts, light and dark, following the computer's setting

Pages:

- **Queue:** a count for each state, then a row per claim with its id, customer, type, summary, amount claimed, state and decision. Each row links to its claim.
- **Claim:** the story, items, documents, policy, trip and claim history on one side. The state, decision, payout, reason, policy section and payment on the other.
- **Instructions:** the exact text the agent reads, with no way to edit it.

State colors: Cerulean for waiting, Marigold for in progress, Coral for waiting for sign-off, Sea Green for decided. Each also has its name in words.

Success criteria:

- [x] The queue shows 25 rows in order, and the four counts add up to 25
- [x] Opening `CLM-1001` shows its story, 3 items, 4 documents, Premium policy and earlier claim
- [x] A claim with no decision says so, and a decided one shows all its decision fields
- [x] Money reads like $1,250.00 everywhere
- [x] The instructions page has no input or button
- [x] When the backend is down, each page says it can't be reached
- [x] vitest covers all three pages and the backend-down message
- [x] In the browser, all pages read well in light and dark mode, with no console errors

## Phase 5: Live steps and sign-off

**Builds:** the parts of the claim page that change while the agent works.

**Why polling:** asking every 2 seconds needs no extra machinery on either side. At this size, streaming would add code with no benefit a handler would notice.

Files: `dashboard/src/Steps.tsx`, `dashboard/src/SignOff.tsx`, `ClaimPage.tsx`.

- **Steps:** a list in order, each in plain words such as "Read the policy" or "Recorded a decision", with its time. Details open on a click.
- **Sign-off:** shown only on a claim waiting for sign-off, with the payout, a list of handlers and a "Sign off and pay" button. The button works once a handler is chosen.
- **Afterward:** the page shows who signed off, when, and the amount paid. If the backend refuses, its reason is shown.

Success criteria:

- [x] With `CLM-1002` open, `uv run -m agent CLM-1002` makes steps appear and the state change without a refresh (checked with `MODEL_NAME=openrouter/free`)
- [x] On an over-limit approval, signing off as Dana Whitfield shows the name, the time and the amount paid
- [x] The sign-off panel is absent from claims in the other three states
- [x] vitest covers the steps, the panel, the disabled button and a refusal from the backend

## Phase 6: End-to-end tests and the full queue

**Builds:** the Playwright tests, then a run of the whole pilot.

**Why separate servers:** today's Playwright setup reuses whatever is running on ports 8000 and 5173. Tests that decide claims would then change your working database.

Files: `playwright.config.ts`, `dashboard/vite.config.ts`, `e2e/pilot.spec.ts` in place of `e2e/health.spec.ts`, `docs/STATUS.md`.

1. Run the tests on ports 8001 and 5174 with their own database, reset at the start.
2. Play the agent's part through API calls, so no test uses a model. Each test uses a different claim.
3. Reset the working database and run the full queue with the real model.
4. Finish `docs/STATUS.md`: what's built, every command and the known limits.

Success criteria (the two open ones need OpenRouter credit):

- [x] Tests cover the queue, a claim whose steps arrive live, the instructions, and a blocked payment followed by a sign-off
- [x] After the tests run, the working database is unchanged
- [ ] After `uv run -m agent` on the full queue, every claim is decided or waiting for sign-off
- [ ] Every approval of $1,000 or less is paid the exact payout, and nothing over $1,000 is paid without a sign-off
- [x] `npm run check` passes in full, with coverage of 80% or more and no rule or threshold changed

## Limits to know about

- **Accuracy isn't measured in this build.** The handlers' answers are in `data/evals/`, which I won't open unless you ask.
- **The manual is out of scope**, so the agent may differ from a handler on claims the wording doesn't settle.
- **The model can make mistakes**, such as wrong arithmetic or forgetting to pay. An approved but unpaid claim is shown as "Not paid" in the dashboard. I report any that turn up in Phase 6.
- **There's no sign-in**, so anyone using the screens can sign off under any handler's name.
- **`data/knowledge.json` isn't used**, as neither the spec nor `data/README.md` mentions it.
- **Phases 3, 5 and 6 use your OpenRouter credit.** The full queue in Phase 6 uses the most.
- **Browser checks use the Playwright MCP server**, which is set up for this project. Its tools load when Claude Code restarts.
