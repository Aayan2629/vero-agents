"""What each agent hands to the next. The model fills these shapes exactly (structured outputs)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..evidence import KINDS

Verdict = Literal["fair", "a_bit_high", "high", "low", "no_verdict"]
Kind = Literal[tuple(KINDS)]  # type: ignore[valid-type]
Status = Literal["true", "false", "cant_tell"]
Rule = Literal["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11"]


class RentDraft(BaseModel):
    verdict: Verdict
    why: str = Field(description="One sentence a renter can read, with the numbers")
    listing_is_like_for_like: bool = Field(description="False if the ad itself isn't a normal whole-home lease: "
                                           "rooms in a share house, furnished or short stay, or a studio sold as a bedroom")
    listing_issue: str = Field(description="What's unusual about the listing, or an empty string")


class ClaimDraft(BaseModel):
    quote: str = Field(description="The selling point, copied word for word from the ad")
    kind: Kind
    status: Status
    how: str = Field(description="Short reason with the number from the evidence, e.g. 'walking route: 9 min to Redfern'")
    tools_used: list[str] = Field(description="Names of the evidence entries this rests on")


class ClaimsDraft(BaseModel):
    claims: list[ClaimDraft]


class Decision(BaseModel):
    index: int = Field(description="The claim's index field, exactly as given")
    quote: str = Field("", description="The claim's quote, copied exactly, so the decision can't land on the wrong claim")
    action: Literal["approve", "downgrade", "send_back"]
    rule: Rule
    note: str = Field(description="Why, in one short sentence")


class Review(BaseModel):
    decisions: list[Decision]


class SingleReport(BaseModel):
    rent_verdict: Verdict
    rent_why: str
    claims: list[ClaimDraft]
