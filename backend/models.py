"""What the API takes and returns."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

State = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Outcome = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message"]
Money = Annotated[
    float, Field(ge=0, allow_inf_nan=False), AfterValidator(lambda x: round(x, 2))
]
Text = Annotated[str, Field(min_length=1)]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: Outcome
    payout: float
    reason: str
    policy_section: str
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    state: State
    decision: Outcome | None


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    state: State
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    name: str
    content: str
    recorded_at: str


class Instructions(BaseModel):
    text: str


class StartRequest(BaseModel):
    thread_id: Text


class StepRequest(BaseModel):
    kind: StepKind
    name: Text
    content: str


class DecisionRequest(BaseModel):
    decision: Outcome
    payout: Money
    reason: Text
    policy_section: Text

    @model_validator(mode="after")
    def check_payout(self) -> Self:
        if self.decision == "approve" and self.payout == 0:
            raise ValueError("An approval needs a payout above zero.")
        if self.decision != "approve" and self.payout > 0:
            raise ValueError("Only an approval has a payout. Use 0.")
        return self


class PaymentRequest(BaseModel):
    amount: Money


class SignOffRequest(BaseModel):
    handler_id: Text
