# The claims pilot: interview guide

How the UnderCover pilot works, why it's built this way, what else could have been done, and how to talk about it. It describes the code as of commit `c8b0f93`.

Contents:

1. The project in one minute
2. Architecture
3. One claim, end to end
4. Core concepts
5. The files, explained
6. Design decisions and alternatives
7. How it's tested
8. Weaknesses, and what production needs
9. Interview questions and answers
10. Stories and numbers to remember

---

## 1. The project in one minute

> UnderCover is a fictional travel insurer whose claims handlers work a queue by hand. I directed the build of a pilot in which an AI agent reads each claim, the customer's policy and the policy wording, then approves, declines or refers the claim. It works out the payout and explains its decision. Handlers watch each step in a dashboard. Any payout over $1,000 is blocked by the backend until a handler signs off, whatever the model says or tries to do.

The idea to lead with: **the model makes the judgment, and ordinary code enforces the rules.**

The stack: Python 3.12, FastAPI, SQLite, LangChain's `create_agent`, OpenRouter, React with TypeScript and Vite, pytest, vitest and Playwright.

Be ready to say how it was built. You wrote the direction and reviewed the plan, and a coding agent wrote the code. Interviewers may ask, and being able to explain every decision below is what counts.

---

## 2. Architecture

```
  Command line                                     Handler's browser
  uv run -m agent                                  React dashboard
        |                                                 |
        v                                                 | asks every 2 seconds
  +--------------+   tools and steps, over HTTP    +------v---------------+
  |    Agent     | ------------------------------> |  Backend (FastAPI)   |
  | create_agent | <------------------------------ |  rules.py            |
  +------+-------+   records, or a refusal         +------+---------------+
         |                                                |
         | messages and tool calls                        v
         v                                         SQLite, filled from data/
  Model, through OpenRouter
```

Three programs, one source of truth:

- **The backend** owns the data and the rules. Nothing else touches the database.
- **The agent** is a client of the backend. It has five tools, each one an API call.
- **The dashboard** is another client of the same backend.

The agent and the dashboard never talk to each other. The agent writes its steps to the backend, and the dashboard reads them there.

Why this shape works:

- The rules live in one place, and both clients are held to them.
- The agent can be replaced (another model, another framework) without touching the rules or the screens.
- Each part can be tested without the others.

---

## 3. One claim, end to end

`uv run -m agent CLM-1001`:

1. `agent/__main__.py` reads the claim id and makes a thread id, such as `CLM-1001-3f9a1c2b`.
2. `run` calls `start_claim`. The state goes from waiting to in progress.
3. `run` fetches the instructions, with the policy wording, from the backend. This becomes the system prompt.
4. The model receives the system prompt, the message "Decide claim CLM-1001." and the descriptions of the five tools.
5. The model replies with a tool call, such as `get_claim("CLM-1001")`. LangChain runs that function and gives the result back to the model.
6. This repeats: get the policy, get the claim history, decide.
7. `decide_claim` posts the decision. The backend checks its shape and the rules, then saves it.
8. For $1,000 or less, the model calls `pay_claim` and the backend pays.
9. For more than $1,000, the state becomes waiting for sign-off, and any payment returns a 409 refusal.
10. A handler picks their name and presses "Sign off and pay". The backend saves the sign-off and the payment together.

Every tool call, result and message is also posted to the backend as a step, so the dashboard shows the work as it happens.

The states:

```
waiting --start--> in progress --decide--> decided            (decline, refer, or approve up to $1,000)
                                    |
                                    +-----> waiting for sign-off --sign off--> decided and paid
                                            (approve over $1,000)
```

---

## 4. Core concepts

**Agent.** A model in a loop with tools. The model picks the next action, code runs it, and the result goes back to the model, until it answers without a tool call. The difference from a fixed workflow is who picks the next step: the model, or the code.

**Tool calling.** The model never runs anything. It returns a structured request: a tool name and arguments. Our code decides whether and how to run it. That gap is where control lives.

**System prompt.** The standing instructions sent with every model call. Here it's `backend/instructions.md` followed by the policy wording.

**Guardrail.** A limit on what the system can do. A prompt is a soft guardrail, because the model can ignore it. A check in the backend is a hard one.

**Human in the loop.** A person approves an action before it takes effect. Here, that's sign-off on payouts over $1,000.

**Least privilege.** Give each part only what it needs. The agent has no sign-off tool, and its tools never return the customer's email, phone, address or date of birth.

**Grounding.** Making the model answer from supplied text rather than its memory. The whole policy wording is in the prompt, and each decision must name a section.

**Observability.** Being able to see what the agent did and why. Each step is saved with its content and time.

**Thread id.** A name for one run of the agent. Today it only labels the saved steps. With a LangGraph checkpointer, the same id would let a stopped run resume.

**Derived state.** Working a value out from facts instead of storing it. A claim's state is computed from its decision, sign-off and start time.

**Atomic transaction.** Several changes that all succeed or all fail. A sign-off and its payment are saved this way.

**Idempotency.** Doing something twice has the same effect as doing it once. Paying isn't fully idempotent here: a second payment is refused, not repeated or ignored.

---

## 5. The files, explained

### `backend/rules.py`: the business rules

The most important file. It knows nothing about AI.

- `claim_state` works out the four states from three facts: started, decision, sign-off. The test is `payout > limit`, so exactly $1,000 needs no sign-off, which matches the spec's "over $1,000".
- `payout_limit` reads the limit from the company record, which comes from `data/company.json`. The number isn't in the code.
- `load_claim` gathers the record, decision, sign-off and payment into one object.
- `require` turns a broken rule into a 409 with a plain sentence. The model and the handler both read that sentence.
- `start` allows a restart if there's no decision, and clears the old steps.
- `decide` allows one decision, and only after the claim is started.
- `pay` is the guardrail. It checks, in order: approved, not already paid, exact amount, signed off if over the limit.
- `sign_off` saves the sign-off and then calls the same `pay`, so there's one path to a payment and no shortcut around it.

### `backend/db.py`: the database

- Business records are kept as JSON, in the shape the source files have. What the pilot adds (steps, decisions, sign-offs, payments) gets proper columns.
- `claim_id` is the primary key of `decisions`, `sign_offs` and `payments`. Even if two requests raced past the checks in `pay`, the database would refuse the second row.
- `seed` loads five JSON files by name. It never scans the folder, so the answer key in `data/evals/` can't get in by accident.
- `transaction` gives each request its own connection. It commits on success and rolls back on an error.
- `scope="function"` makes the commit happen before the response is sent. By default, FastAPI runs that cleanup after the response, so a fast client could ask again and read old data.

### `backend/models.py`: the shapes

- Pydantic models check every request. A bad shape returns a 422 before any rule runs.
- `DecisionRequest` has a check across fields: an approval needs a payout above zero, and a decline or referral must have zero.
- `Money` refuses negatives, infinity and NaN, and rounds to cents.
- Response models also act as a filter. `PreviousClaim` has no contact fields, so they can't leak from the customer record.

### `backend/main.py`: the API

- Each route is thin: it takes the request and calls a rule.
- Every operation has an `operation_id`, a one-line docstring and no optional inputs. That's the project's standard, and it makes each operation easy to describe to a model as a tool.
- `lifespan` creates the database on the first start.

### `backend/instructions.md`: the prompt

Eight numbered steps: read, check dates, find the benefit, check documents, choose, work out the payout, record, pay. The dashboard shows this exact text, so handlers can see what the agent was told.

### `agent/main.py`: the agent

- Five tools, each a thin call to the API. The docstring is what the model reads to decide when to use a tool, so it's part of the prompt.
- `ask` returns the backend's reply as text **even for a refusal**. The model can then read "A payout over $1,000.00 needs a handler's sign-off first." and adjust. Only a server error (5xx) stops the run.
- `model` points LangChain's OpenAI client at OpenRouter. `MODEL_NAME` changes the model with no code change.
- `run` starts the claim, builds the agent and streams it. `stream_mode="updates"` gives each new message as it appears, which is how steps reach the dashboard live.
- `run` accepts a model as a parameter. That's how tests pass in a stub.

### `agent/__main__.py`: the commands

Works one claim, or every waiting claim in order, and prints one line for each.

### The dashboard

- `usePolling.ts` loads now, then again 2 seconds after each reply. Waiting for the reply means slow requests never pile up. The `active` flag stops an old page from updating after you leave it.
- `api.ts` is the only file that calls the backend. It tells "can't be reached" apart from a refusal with a reason.
- `ClaimPage.tsx` loads the claim, then its policy, history and steps together with `Promise.all`.
- `SignOff.tsx` appears only when a claim is waiting for sign-off. Hiding it is for convenience. The security is in the backend, which refuses in any other state.
- `App.tsx` picks the page from the link after `#`, so there's no routing library.

---

## 6. Design decisions and alternatives

### Enforce the $1,000 rule in the backend

- **Why:** a prompt can be ignored, misread or attacked. The spec asks for the block to hold "even if the agent tries to pay".
- **In the prompt only:** simple, but a request rather than a control.
- **In the agent's framework** (middleware or a LangGraph interrupt): good for pausing a run, but it only protects calls made through that agent.
- **Choice:** the backend, since every payment passes through it. The prompt mentions the limit too, only to save a wasted call.

### An agent rather than a fixed workflow

- **Why:** claims vary, and the model can react to what it finds or to a refusal.
- **Fixed workflow:** code fetches the claim, policy and history, and one model call returns a structured decision. It's cheaper, faster and more predictable.
- **Rules engine with no model:** exact and auditable, but it can't read a free-text story.
- **Honest view:** every claim here needs the same three reads, so a workflow would be a strong rival today. An agent pays off as the tools and the variety grow.

### The model does the arithmetic

- **Why:** it was the smallest thing that worked for a pilot.
- **Alternative:** the model picks out the eligible items and code applies the plan's limits, deductible and maximum.
- **Honest view:** this is the weakest choice. In a live test, a free model used the wrong plan's limits (see section 10). Moving the sums into code is the first change to make.

### The whole policy wording in the prompt, not RAG

- **Why:** the wording is about 7,700 characters, so it fits easily, and nothing can be missed by a bad search.
- **RAG** (search for relevant passages, then send only those): needed when documents are too long or too many. It adds a new way to fail, which is retrieving the wrong passage.
- **When to switch:** many products, countries or versions, or long manuals.

### `create_agent` rather than another framework

- **Why:** it supplies the loop, the tool schemas and streaming, so our code is only tools, prompt and step recording. It's also the project's chosen stack.
- **A hand-written loop:** few lines and full control, but you own the retries, streaming and message formats.
- **A LangGraph graph:** explicit steps, saved state and pauses. Better when runs must survive a crash or wait days for a person.
- **Agents SDKs from model providers:** a similar loop, often tied more closely to one provider's models.

### The agent goes through the API

- **Straight to the database:** less code, but it would skip the rules.
- **MCP** (a standard way to offer tools to agents): useful when several agents or outside clients share the tools. For one agent and five tools it adds a layer.

### SQLite

- **Why:** no server to run, one file, real transactions. Right for one machine and a few users.
- **PostgreSQL:** needed for many writers, several servers, proper roles and managed backups.
- **JSON files or memory:** no transactions, and lost or damaged state after a crash.

### State is worked out, not stored

- **Why:** a stored status can disagree with the facts, such as "decided" with no decision. A computed one can't.
- **A status column:** faster to filter in SQL, but every change must keep it right.
- **Event sourcing** (store every event, rebuild the state): a full history, at the cost of more machinery.

### Polling every 2 seconds

- **Why:** very little code, it recovers by itself after an outage, and a 2-second delay is fine for a handler.
- **Server-Sent Events:** the server pushes updates one way. The natural next step with many users.
- **WebSockets:** two-way and instant, but this page only needs one direction.
- **Cost of the choice:** an open claim page makes 4 requests every 2 seconds.

### Sign-off also pays

- **Why:** one transaction, so a claim can't be signed off and left unpaid.
- **Two buttons:** separates approval from payment, which some companies require for audit. It adds a state to handle.

### Refusals go back to the model as text

- **Why:** the model can correct itself, for example after sending the wrong id.
- **Raising an error:** simpler, but one small mistake would end the run.
- **The line drawn:** 4xx means the request was wrong, so tell the model. 5xx means the system is broken, so stop.

### OpenRouter

- **Why:** one key and one API for many models, so changing model is a setting.
- **A provider's API directly:** one less company handling the data, and the provider's newest features first.
- **A model run on your own servers:** the most private, with more to operate.

---

## 7. How it's tested

At commit `c8b0f93`: 34 Python tests, 17 dashboard tests and 4 browser tests, with 99% and 98% statement coverage.

- **Rules:** each one is tested through the real API with a temporary database. This includes the edges: $1,000.00 passes and $1,000.01 is blocked.
- **The agent:** a stub model plays a fixed script of replies. The tools, API, rules and database are all real, so only the model is replaced. One script tries to pay $2,500 and is refused.
- **The dashboard:** the backend is faked, and tests check what a person would see.
- **End to end:** Playwright drives a browser against real servers on their own ports and database.

**Why no test calls a real model:** it would be slow, cost money and give different answers each time. Tests answer "does the system behave?". A separate question is "does the model decide well?", and that needs an evaluation.

**An evaluation** runs the agent on claims with known answers and scores the decision and the payout. The handlers' answers exist, but this pilot hasn't been scored against them. Say so plainly if asked.

---

## 8. Weaknesses, and what production needs

Naming these yourself is stronger than being caught by them.

| Weakness today | What I'd do |
|---|---|
| Accuracy hasn't been measured | Score against the handlers' decisions, on both decision and payout, and set a bar before launch |
| The model does the payout arithmetic | Calculate it in code from structured items |
| The backend trusts any payout up to $1,000 | Also check it against the amount claimed and the plan's maximum |
| Documents and stories are untrusted text, so one could carry instructions to the model (prompt injection) | Treat them as data, scan for instructions, and limit what a fooled agent could do |
| A run that stops between approval and payment leaves the claim unpaid | Durable runs that resume, or a job that pays approved claims |
| No sign-in, so anyone can sign off under any name | Sign-in, roles, and the handler taken from the session |
| The agent and dashboard aren't told apart by the API | A separate credential for the agent that can't sign off |
| Money is stored as floating point, rounded to cents | Whole cents or a decimal type |
| The queue page runs about 150 small queries per load (6 per claim) | One joined query, and paging |
| Claims are worked one at a time, and an error stops the queue | A job queue with workers, retries and time limits |
| Two requests at once could pass a check together. The primary key stops a double payment, but as a 500 rather than a clean 409 | A write lock at the start of the transaction |
| Restarting a claim deletes its old steps | Keep every run for audit |

---

## 9. Interview questions and answers

### Architecture and design

**Walk me through the architecture.**
Three parts. A FastAPI backend owns the data and the rules. An agent and a React dashboard are both clients of it. The agent reads and decides through five tools that are API calls, and records each step. The dashboard polls the same API, so handlers see the work live and sign off large payouts.

**How do you stop the agent from paying too much?**
In layers. The prompt tells it the limit. It has no sign-off tool. The backend refuses any payment over $1,000 without a sign-off, and refuses any amount that differs from the approved payout. The database allows one payment per claim. What it doesn't catch yet is a wrong payout under $1,000, which needs a check against the plan's limits.

**Why not put the rule in the prompt?**
A prompt influences a model but doesn't bind it. Money rules need a guarantee, so they belong in code that runs whatever the model says.

**Why does the agent use HTTP rather than calling Python functions?**
So there's one gate for every client, and so the agent can run somewhere else later. The cost is a little latency.

**Why compute the state?**
So it can't contradict the records. With four states and three facts it's a small pure function that's easy to test.

**How would you scale it to 100,000 claims a day?**
That's just over one a second on average. Move to PostgreSQL, put claims on a queue with many workers, make runs durable, replace polling with pushed updates, and page the queue. The model calls become the limit, so I'd watch rate limits and cost, and send easy claims to a smaller model.

### Agents and models

**What makes this an agent rather than a chatbot or a workflow?**
The model chooses which tool to call next based on what it has read, and its actions change something real. In a workflow the code sets the order.

**When would you not use an agent?**
When the steps are always the same. A fixed workflow is cheaper, faster and easier to test. This pilot is close to that line.

**How do you handle hallucination?**
The wording is in the prompt, the decision has to name a section, the backend checks what can be checked, and large payouts go to a person. None of that proves the reasoning is right, so you also need an evaluation.

**What happens when a tool call fails?**
A refusal goes back to the model as text so it can correct itself. A server failure stops the run. I saw the first case live: the model guessed a policy id, got "not found", and I improved the tool's description to say where the id comes from.

**How do you choose a model?**
Score several on the same claims, then compare accuracy, cost and speed. Here changing model is one environment variable, so that comparison is easy to run.

**How would you defend against prompt injection?**
Assume it will sometimes work and limit the damage: few tools, no sign-off tool, and limits in the backend. Then lower the odds, by marking customer text as data and scanning it for instructions.

**Why low reasoning effort?**
Cost and speed. It's the project's default. I'd raise it only if an evaluation showed better decisions.

### Data and backend

**Why a 409 rather than a 400 or 403?**
409 means the request is fine but conflicts with the current state, such as paying a claim that isn't signed off. 422 is for a badly formed request, and 404 for an unknown id. A 403 would be about who is asking.

**How do you prevent a double payment?**
The rule checks for an existing payment, and the claim id is the primary key of the payments table, so the database refuses a second one. With a real payment provider I'd also send an idempotency key, so a retry can't pay twice.

**Why is `scope="function"` there?**
It commits the transaction before the response goes out. Otherwise the agent could get "saved" and then read old data on its next call.

**How is personal data protected?**
The API returns only named fields, so contact details never leave the backend. The customer's name and medical documents do reach the model, since the decision needs them. In production that calls for a data agreement with the model provider and a retention policy.

### Testing and quality

**How do you test something that isn't deterministic?**
Split it. Test everything around the model with a scripted stub, which is deterministic. Measure the model itself with an evaluation on known answers, and treat that as a score rather than a pass or fail.

**How do you know the agent never saw the answers?**
The loader reads named files only, and a test records every file opened and compares the list.

**What would you monitor in production?**
Agreement with handlers, the rates of approve, decline and refer, how often handlers disagree at sign-off, cost and time per claim, refused tool calls, and claims stuck in progress or approved but unpaid.

### Judgment

**What would you do differently?**
Move the payout sums into code, and run an evaluation before building more screens. Both address the biggest risk, which is a confident wrong number.

**How would you convince a cautious insurer to launch this?**
Run it beside the handlers first, deciding but not paying, and compare. Then let it pay small, simple claims, and raise the limit as the evidence builds. The $1,000 limit is already a setting.

---

## 10. Stories and numbers to remember

**The wrong plan.** On claim `CLM-1002`, a free model approved $240 on a lost suitcase. The policy was Premium, but it used Economy's $150 item limit and $100 deductible. By the wording, the sum is:

- Items, each up to $300: 280 + 300 + 160 + 110 + 60 + 120 = $1,030
- Less the airline's $400 = $630
- Less the $50 deductible = **$580**

The reason it gave was fluent and named the right section, and the number was wrong. The lesson: a convincing explanation isn't evidence, and arithmetic belongs in code. (The $580 is worked out from the wording, not checked against a handler's answer.)

**The stalled run.** On the same claim, the model stalled after approving and before paying, and the run was stopped. The claim was left approved and unpaid. The lesson: a decision and its follow-up action need durable steps.

**The guessed ids.** The first live call asked for the claim, policy and history at once and guessed the ids. Two came back "not found". Saying in each tool's description where its id comes from was the fix, and the next two runs used the right ids. The lesson: a tool's description is part of the prompt.

**Numbers:**

- 25 claims in the queue, 5 tools, 13 API operations, 4 states
- $1,000 limit, checked at $1,000.00 and $1,000.01
- 34 Python, 17 dashboard and 4 browser tests
- 2 claims decided live on a free model. The full queue hasn't been run with the default model yet

**Don't claim** an accuracy figure, production use or real payments. None of those exist yet.
