from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, model_validator


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    intent: Literal[
        "provide_details",
        "confirm",
        "cancel",
        "reschedule",
        "not_home",
        "question",
        "opt_out",
        "unclear",
    ]
    appliance: str | None
    problem: str | None
    landmark: str | None
    preferred_slot: Literal["S1", "S2", "S3", "S4"] | None
    slot_clarity: Literal["clear", "vague", "none"]
    urgent: bool
    safety_reason: str | None
    question: str | None
    language: Literal["en", "hi", "mixed"]

    @model_validator(mode="after")
    def consistent(self):
        if bool(self.preferred_slot) != (self.slot_clarity == "clear"):
            raise ValueError("Only clear times have a slot")
        return self


class Answer(BaseModel):
    found: bool
    answer: str
    source_ids: list[str]


class State(TypedDict, total=False):
    run_id: str
    visit_id: str
    customer_id: str
    attempts: int
    wrong_keys: int
    key: str
    turns: list[dict]
    extraction: dict
    clarify_count: dict
    clarifying: str | None
    freed_slot: dict | None
    needs_human: bool
    priority: str
    reasons: list[str]
    visit: dict
    intent: str
    details: dict
    language: str
    route: str
    error: str
    offered: list[str]
    answered: bool
    resolution: str
    question: str
    action: str
    decision_reason: str
