from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.domain import ActionKind, AgentRole, DocumentKind, PartyKind, PropertyStatus


class PartyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: PartyKind = PartyKind.INDIVIDUAL
    email: str | None = Field(default=None, max_length=320)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentCreate(BaseModel):
    party_id: str
    name: str = Field(min_length=1, max_length=200)
    role: AgentRole
    patience: int = Field(ge=0, le=100)
    aggressiveness: int = Field(ge=0, le=100)
    price_floor: Decimal | None = Field(default=None, ge=0)
    price_ceiling: Decimal | None = Field(default=None, ge=0)
    strategy: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_price_boundary(self) -> "AgentCreate":
        if self.role == AgentRole.BUYER and self.price_floor is not None:
            raise ValueError("buyer agents use price_ceiling, not price_floor")
        if self.role == AgentRole.SELLER and self.price_ceiling is not None:
            raise ValueError("seller agents use price_floor, not price_ceiling")
        return self


class PropertyCreate(BaseModel):
    external_ref: str | None = Field(default=None, max_length=100)
    status: PropertyStatus = PropertyStatus.ACTIVE
    property_type: str = Field(min_length=1, max_length=50)
    address_line1: str = Field(min_length=1, max_length=250)
    address_line2: str | None = None
    city: str = Field(min_length=1, max_length=120)
    region: str = Field(min_length=1, max_length=120)
    postal_code: str = Field(min_length=1, max_length=30)
    country: str = Field(default="US", min_length=2, max_length=2)
    list_price: Decimal = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    bedrooms: Decimal | None = Field(default=None, ge=0)
    bathrooms: Decimal | None = Field(default=None, ge=0)
    floor_number: int | None = Field(default=None, ge=-5)
    total_floors: int | None = Field(default=None, ge=1)
    interior_sqft: int | None = Field(default=None, gt=0)
    lot_sqft: int | None = Field(default=None, gt=0)
    year_built: int | None = Field(default=None, ge=1600, le=2200)
    parking_spaces: int | None = Field(default=None, ge=0)
    hoa_monthly: Decimal | None = Field(default=None, ge=0)
    annual_taxes: Decimal | None = Field(default=None, ge=0)
    description: str | None = None
    restrictions: list[Any] = Field(default_factory=list)
    features: list[Any] = Field(default_factory=list)
    disclosures: list[Any] = Field(default_factory=list)
    valuation: dict[str, Any] = Field(default_factory=dict)
    geo: dict[str, Any] = Field(default_factory=dict)
    custom_metadata: dict[str, Any] = Field(default_factory=dict)


class NegotiationCreate(BaseModel):
    property_id: str
    created_by_party_id: str
    title: str = Field(min_length=1, max_length=250)
    agent_ids: list[str] = Field(min_length=2)
    max_rounds: int = Field(default=20, ge=1, le=200)
    expires_at: datetime | None = None
    rules: dict[str, Any] = Field(default_factory=dict)


class ActionCreate(BaseModel):
    participant_id: str
    kind: ActionKind
    payload: dict[str, Any] = Field(default_factory=dict)
    rationale: str = Field(min_length=1, max_length=5000)


class ActionDecision(BaseModel):
    approved: bool
    decided_by_party_id: str
    note: str | None = Field(default=None, max_length=2000)


class TurnRequest(BaseModel):
    participant_id: str


class AgentJoin(BaseModel):
    agent_id: str


class DemoDealCreate(BaseModel):
    property_id: str
    role: AgentRole
    human_name: str = Field(min_length=1, max_length=200)
    human_email: str | None = Field(default=None, max_length=320)
    agent_name: str = Field(min_length=1, max_length=200)
    patience: int = Field(ge=0, le=100)
    aggressiveness: int = Field(ge=0, le=100)
    price_limit: Decimal = Field(gt=0)
    competitor_count: int = Field(default=2, ge=1, le=5)
    max_rounds: int = Field(default=16, ge=2, le=100)
    strategy: dict[str, Any] = Field(default_factory=dict)


class DocumentRequestPayload(BaseModel):
    kind: DocumentKind = DocumentKind.NEGOTIATION_SUMMARY


class OfferPayload(BaseModel):
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    supersedes_offer_id: str | None = None
    earnest_money: Decimal | None = Field(default=None, ge=0)
    financing: str | None = None
    closing_date: date | None = None
    contingencies: list[Any] = Field(default_factory=list)
    terms: dict[str, Any] = Field(default_factory=dict)


class OfferReferencePayload(BaseModel):
    offer_id: str


class MessagePayload(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    in_reply_to_id: str | None = None
