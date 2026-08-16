import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return str(uuid.uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Party(TimestampMixin, Base):
    __tablename__ = "parties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30), default="individual")
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)


class AgentProfile(TimestampMixin, Base):
    __tablename__ = "agent_profiles"
    __table_args__ = (Index("ix_agent_profiles_party_role", "party_id", "role"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    party_id: Mapped[str] = mapped_column(ForeignKey("parties.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    patience: Mapped[int] = mapped_column(Integer)
    aggressiveness: Mapped[int] = mapped_column(Integer)
    price_floor: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    price_ceiling: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    strategy: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Property(TimestampMixin, Base):
    __tablename__ = "properties"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    external_ref: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    property_type: Mapped[str] = mapped_column(String(50))
    address_line1: Mapped[str] = mapped_column(String(250))
    address_line2: Mapped[str | None] = mapped_column(String(250), nullable=True)
    city: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(120))
    postal_code: Mapped[str] = mapped_column(String(30))
    country: Mapped[str] = mapped_column(String(2), default="US")
    list_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    bedrooms: Mapped[Decimal | None] = mapped_column(Numeric(4, 1), nullable=True)
    bathrooms: Mapped[Decimal | None] = mapped_column(Numeric(4, 1), nullable=True)
    floor_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_floors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interior_sqft: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lot_sqft: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_built: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parking_spaces: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hoa_monthly: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    annual_taxes: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    restrictions: Mapped[list[Any]] = mapped_column(JSON, default=list)
    features: Mapped[list[Any]] = mapped_column(JSON, default=list)
    disclosures: Mapped[list[Any]] = mapped_column(JSON, default=list)
    valuation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    geo: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    custom_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Negotiation(TimestampMixin, Base):
    __tablename__ = "negotiations"
    __table_args__ = (Index("ix_negotiations_property_status", "property_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id"))
    created_by_party_id: Mapped[str] = mapped_column(ForeignKey("parties.id"))
    title: Mapped[str] = mapped_column(String(250))
    status: Mapped[str] = mapped_column(String(30), default="draft")
    round_number: Mapped[int] = mapped_column(Integer, default=0)
    max_rounds: Mapped[int] = mapped_column(Integer, default=20)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class NegotiationParticipant(TimestampMixin, Base):
    __tablename__ = "negotiation_participants"
    __table_args__ = (
        UniqueConstraint("negotiation_id", "agent_id", name="uq_negotiation_agent"),
        Index("ix_participants_negotiation_side", "negotiation_id", "side"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agent_profiles.id"))
    side: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="active")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class ActionProposal(Base):
    __tablename__ = "action_proposals"
    __table_args__ = (
        Index("ix_action_proposals_pending", "negotiation_id", "status", "requested_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    participant_id: Mapped[str] = mapped_column(ForeignKey("negotiation_participants.id"))
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rationale: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="pending_approval")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_party_id: Mapped[str | None] = mapped_column(ForeignKey("parties.id"), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (Index("ix_offers_negotiation_status", "negotiation_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    participant_id: Mapped[str] = mapped_column(ForeignKey("negotiation_participants.id"))
    action_proposal_id: Mapped[str] = mapped_column(ForeignKey("action_proposals.id"), unique=True)
    supersedes_offer_id: Mapped[str | None] = mapped_column(ForeignKey("offers.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="active")
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    earnest_money: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    financing: Mapped[str | None] = mapped_column(String(100), nullable=True)
    closing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    contingencies: Mapped[list[Any]] = mapped_column(JSON, default=list)
    terms: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_negotiation_created", "negotiation_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    participant_id: Mapped[str | None] = mapped_column(
        ForeignKey("negotiation_participants.id"), nullable=True
    )
    action_proposal_id: Mapped[str | None] = mapped_column(
        ForeignKey("action_proposals.id"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(30))
    body: Mapped[str] = mapped_column(Text)
    in_reply_to_id: Mapped[str | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    visible_to_all: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NegotiationEvent(Base):
    __tablename__ = "negotiation_events"
    __table_args__ = (
        UniqueConstraint("negotiation_id", "sequence", name="uq_event_sequence"),
        Index("ix_events_negotiation_sequence", "negotiation_id", "sequence"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(80))
    participant_id: Mapped[str | None] = mapped_column(
        ForeignKey("negotiation_participants.id"), nullable=True
    )
    action_proposal_id: Mapped[str | None] = mapped_column(
        ForeignKey("action_proposals.id"), nullable=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("negotiation_id", "kind", "version", name="uq_document_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    negotiation_id: Mapped[str] = mapped_column(ForeignKey("negotiations.id", ondelete="CASCADE"))
    action_proposal_id: Mapped[str] = mapped_column(ForeignKey("action_proposals.id"))
    kind: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(250))
    content_markdown: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
