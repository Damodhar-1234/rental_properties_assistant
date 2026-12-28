"""Request, response and agent-output models. This is the contract with the mobile app."""

import hashlib
import json
import re
import unicodedata
from enum import StrEnum
from typing import Annotated, Self
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Preference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _normalise(text: str) -> str:
    """Fold case, punctuation and spacing so '2-BHK ' and '2 bhk' are the same."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[-_,;.]+", " ", text).split())


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ] = Field(examples=["Indiranagar, Bangalore"])
    budget_min: int = Field(ge=0, le=1_000_000_000, examples=[20000])
    budget_max: int = Field(gt=0, le=1_000_000_000, examples=[30000])
    currency: str = Field(pattern=r"^[A-Z]{3}$", examples=["INR"])
    preferences: list[Preference] = Field(
        default_factory=list, max_length=15, examples=[["2-BHK", "pet-friendly", "near metro"]]
    )

    @field_validator("location", "preferences")
    @classmethod
    def _no_control_characters(cls, value: str | list[str]) -> str | list[str]:
        if any(unicodedata.category(c) == "Cc" for c in "".join(value)):
            raise ValueError("control characters are not allowed")
        return value

    @model_validator(mode="after")
    def _budget_order(self) -> Self:
        if self.budget_min > self.budget_max:
            raise ValueError("budget_min must not exceed budget_max")
        return self

    def cache_key(self) -> str:
        """Equal for questions that differ only in case, punctuation or preference order."""
        canonical = [
            _normalise(self.location),
            self.budget_min,
            self.budget_max,
            self.currency,
            sorted({_normalise(p) for p in self.preferences}),
        ]
        return hashlib.sha256(json.dumps(canonical).encode()).hexdigest()

    def crew_inputs(self) -> dict[str, str]:
        return {
            "location": self.location,
            "budget_range": f"{self.budget_min}-{self.budget_max} {self.currency} per month",
            "preferences": ", ".join(self.preferences) or "no specific preferences",
        }


class Listing(BaseModel):
    title: str
    address: str | None = Field(description="null if the source does not state it")
    monthly_rent: float | None = Field(description="Number only; null if not stated")
    bedrooms: float | None
    bathrooms: float | None
    area_sqft: float | None
    amenities: list[str]
    pet_policy: str | None
    source_url: str | None = Field(description="Exact URL from the search results")
    pros: list[str]
    cons: list[str]
    score: int = Field(description="0-100 match against the user's preferences")
    recommended: bool = Field(description="true for the top 3-5 listings only")
    recommendation_reason: str | None

    @field_validator("source_url")
    @classmethod
    def _web_links_only(cls, value: str | None) -> str | None:
        # The app opens this link, so never pass through javascript:, intent:, etc.
        try:
            return value if value and urlsplit(value).scheme in {"http", "https"} else None
        except ValueError:
            return None


class Report(BaseModel):
    summary: str = Field(description="2-4 sentence plain-text overview for the user")
    listings: list[Listing] = Field(description="Sorted by monthly_rent, lowest first")


class SearchStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Search(BaseModel):
    """A search as stored in Redis and as returned to clients."""

    id: str
    status: SearchStatus
    query: SearchRequest
    created_at: float
    updated_at: float
    result: Report | None = None
    error: str | None = Field(default=None, description="Stable code, e.g. research_failed")

    @property
    def finished(self) -> bool:
        return self.status in {SearchStatus.SUCCEEDED, SearchStatus.FAILED}
