"""schema.py - the contract every internship record must satisfy."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    field: str = Field(description="Which field this quote supports, e.g. 'stipend'")
    quote: str = Field(description="Exact text copied from the page")


class Stipend(BaseModel):
    status: Literal["paid", "unpaid", "not_disclosed"]
    amount_min: Optional[float] = None
    amount_max: Optional[float] = None
    currency: Optional[str] = Field(None, description="ISO code such as INR or USD")
    period: Optional[Literal["hour", "week", "month", "total"]] = None


class Internship(BaseModel):
    company: str
    role_title: str
    location: str
    work_mode: Literal["onsite", "hybrid", "remote", "not_disclosed"]
    duration: Optional[str] = None
    stipend: Stipend
    eligibility: Optional[str] = None
    last_date: Optional[str] = Field(None, description="YYYY-MM-DD, or null")
    deadline_type: Literal["fixed", "rolling", "not_disclosed"]
    apply_url: str
    evidence: list[Evidence]
