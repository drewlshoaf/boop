from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.agents import MockNegotiator
from app.domain import (
    ActionKind,
    ActionStatus,
    AgentRole,
    DocumentKind,
    NegotiationStatus,
    OfferStatus,
    ParticipantStatus,
)
from app.models import (
    AgentProfile,
    Document,
    Negotiation,
    NegotiationEvent,
    NegotiationParticipant,
    Offer,
    Party,
    Property,
)
from app.services import create_proposal, decide_proposal


async def scenario(session):
    buyer = Party(name="Buyer")
    seller = Party(name="Seller")
    session.add_all([buyer, seller])
    await session.flush()
    buyer_agent = AgentProfile(
        party_id=buyer.id,
        name="Buyer bot",
        role=AgentRole.BUYER,
        patience=80,
        aggressiveness=60,
        price_ceiling=Decimal("975000"),
    )
    seller_agent = AgentProfile(
        party_id=seller.id,
        name="Seller bot",
        role=AgentRole.SELLER,
        patience=60,
        aggressiveness=50,
        price_floor=Decimal("900000"),
    )
    property_ = Property(
        status="active",
        property_type="condo",
        address_line1="1 Main St",
        city="Brooklyn",
        region="NY",
        postal_code="11201",
        list_price=Decimal("1000000"),
    )
    session.add_all([buyer_agent, seller_agent, property_])
    await session.flush()
    negotiation = Negotiation(
        property_id=property_.id,
        created_by_party_id=seller.id,
        title="Test",
        status=NegotiationStatus.ACTIVE,
    )
    session.add(negotiation)
    await session.flush()
    buyer_participant = NegotiationParticipant(
        negotiation_id=negotiation.id,
        agent_id=buyer_agent.id,
        side=AgentRole.BUYER,
        status=ParticipantStatus.ACTIVE,
    )
    seller_participant = NegotiationParticipant(
        negotiation_id=negotiation.id,
        agent_id=seller_agent.id,
        side=AgentRole.SELLER,
        status=ParticipantStatus.ACTIVE,
    )
    session.add_all([buyer_participant, seller_participant])
    await session.flush()
    return {
        "buyer": buyer,
        "seller": seller,
        "buyer_agent": buyer_agent,
        "seller_agent": seller_agent,
        "property": property_,
        "negotiation": negotiation,
        "buyer_participant": buyer_participant,
        "seller_participant": seller_participant,
    }


@pytest.mark.asyncio
async def test_agent_proposal_requires_owner_approval(session):
    data = await scenario(session)
    decision = await MockNegotiator().decide(
        session,
        data["negotiation"],
        data["buyer_participant"],
        data["buyer_agent"],
        data["property"],
    )
    proposal = await create_proposal(
        session,
        data["negotiation"].id,
        data["buyer_participant"].id,
        decision.kind,
        decision.payload,
        decision.rationale,
    )
    assert proposal.status == ActionStatus.PENDING_APPROVAL
    assert await session.scalar(select(Offer)) is None

    with pytest.raises(HTTPException) as exc:
        await decide_proposal(session, proposal.id, True, data["seller"].id, None)
    assert exc.value.status_code == 403

    executed = await decide_proposal(session, proposal.id, True, data["buyer"].id, "Approved")
    offer = await session.scalar(select(Offer))
    assert executed.status == ActionStatus.EXECUTED
    assert offer.status == OfferStatus.ACTIVE
    assert offer.amount <= data["buyer_agent"].price_ceiling


@pytest.mark.asyncio
async def test_counter_and_acceptance_are_logged_in_order(session):
    data = await scenario(session)
    initial = await create_proposal(
        session,
        data["negotiation"].id,
        data["buyer_participant"].id,
        ActionKind.MAKE_OFFER,
        {"amount": "930000", "currency": "USD"},
        "Opening offer",
    )
    await decide_proposal(session, initial.id, True, data["buyer"].id, None)
    first_offer = await session.scalar(select(Offer))

    counter = await create_proposal(
        session,
        data["negotiation"].id,
        data["seller_participant"].id,
        ActionKind.COUNTER_OFFER,
        {
            "amount": "960000",
            "currency": "USD",
            "supersedes_offer_id": first_offer.id,
        },
        "Counter",
    )
    await decide_proposal(session, counter.id, True, data["seller"].id, None)
    second_offer = await session.scalar(select(Offer).where(Offer.status == OfferStatus.ACTIVE))
    assert first_offer.status == OfferStatus.SUPERSEDED

    acceptance = await create_proposal(
        session,
        data["negotiation"].id,
        data["buyer_participant"].id,
        ActionKind.ACCEPT_OFFER,
        {"offer_id": second_offer.id},
        "Within ceiling",
    )
    await decide_proposal(session, acceptance.id, True, data["buyer"].id, None)
    assert second_offer.status == OfferStatus.ACCEPTED
    assert data["negotiation"].status == NegotiationStatus.AGREEMENT_REACHED

    events = list(
        await session.scalars(select(NegotiationEvent).order_by(NegotiationEvent.sequence))
    )
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    assert events[-1].event_type == "negotiation.agreement_reached"


@pytest.mark.asyncio
async def test_document_is_versioned_and_hashed(session):
    data = await scenario(session)
    data["negotiation"].status = NegotiationStatus.AGREEMENT_REACHED
    proposal = await create_proposal(
        session,
        data["negotiation"].id,
        data["seller_participant"].id,
        ActionKind.PRODUCE_DOCUMENT,
        {"kind": DocumentKind.NEGOTIATION_SUMMARY},
        "Create a durable summary",
    )
    await decide_proposal(session, proposal.id, True, data["seller"].id, None)
    document = await session.scalar(select(Document))
    assert document.version == 1
    assert len(document.sha256) == 64
    assert "not legal advice" in document.content_markdown
