from typing import Any

from arq import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.inspection import inspect

from app.db import get_session
from app.domain import (
    ActionStatus,
    AgentRole,
    NegotiationStatus,
    ParticipantStatus,
)
from app.models import (
    ActionProposal,
    AgentProfile,
    Document,
    Message,
    Negotiation,
    NegotiationEvent,
    NegotiationParticipant,
    Offer,
    Party,
    Property,
)
from app.queue import enqueue_turn
from app.schemas import (
    ActionCreate,
    ActionDecision,
    AgentCreate,
    AgentJoin,
    DemoDealCreate,
    NegotiationCreate,
    PartyCreate,
    PropertyCreate,
    TurnRequest,
)
from app.services import append_event, create_proposal, decide_proposal, lock_negotiation

router = APIRouter()


def record(model: Any) -> dict[str, Any]:
    return jsonable_encoder(
        {column.key: getattr(model, column.key) for column in inspect(model).mapper.column_attrs}
    )


def get_redis(request: Request) -> ArqRedis:
    redis = getattr(request.app.state, "redis", None)
    if redis is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Redis queue is unavailable")
    return redis


@router.get("/health", tags=["system"])
async def health(request: Request, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    checks: dict[str, str] = {}
    try:
        await session.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "unavailable"
    redis = getattr(request.app.state, "redis", None)
    try:
        checks["redis"] = "ok" if redis and await redis.ping() else "unavailable"
    except Exception:
        checks["redis"] = "unavailable"
    return {"status": "ok" if set(checks.values()) == {"ok"} else "degraded", "checks": checks}


@router.post("/v1/parties", status_code=status.HTTP_201_CREATED, tags=["marketplace"])
async def create_party(
    body: PartyCreate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    party = Party(
        name=body.name,
        kind=body.kind,
        email=body.email,
        metadata_=body.metadata,
    )
    session.add(party)
    await session.commit()
    await session.refresh(party)
    return record(party)


@router.post("/v1/agents", status_code=status.HTTP_201_CREATED, tags=["marketplace"])
async def create_agent(
    body: AgentCreate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    if await session.get(Party, body.party_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Party not found")
    agent = AgentProfile(**body.model_dump(mode="json"))
    session.add(agent)
    await session.commit()
    await session.refresh(agent)
    return record(agent)


@router.post("/v1/properties", status_code=status.HTTP_201_CREATED, tags=["marketplace"])
async def create_property(
    body: PropertyCreate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    property_ = Property(**body.model_dump(mode="json"))
    session.add(property_)
    await session.commit()
    await session.refresh(property_)
    return record(property_)


@router.get("/v1/properties/{property_id}", tags=["marketplace"])
async def get_property(
    property_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    property_ = await session.get(Property, property_id)
    if property_ is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Property not found")
    return record(property_)


@router.get("/v1/catalog", tags=["marketplace"])
async def get_catalog(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    properties = list(
        await session.scalars(select(Property).order_by(Property.list_price, Property.created_at))
    )
    agents = list(
        await session.scalars(select(AgentProfile).order_by(AgentProfile.role, AgentProfile.name))
    )
    party_ids = {agent.party_id for agent in agents}
    parties = {
        party.id: party
        for party in await session.scalars(select(Party).where(Party.id.in_(party_ids)))
    }
    agent_records = []
    for agent in agents:
        item = record(agent)
        owner = parties.get(agent.party_id)
        item["owner"] = {"id": owner.id, "name": owner.name} if owner else None
        agent_records.append(item)
    negotiation_count = await session.scalar(select(func.count()).select_from(Negotiation))
    return {
        "properties": [record(property_) for property_ in properties],
        "agents": agent_records,
        "stats": {
            "buyers": sum(agent.role == AgentRole.BUYER for agent in agents),
            "sellers": sum(agent.role == AgentRole.SELLER for agent in agents),
            "properties": len(properties),
            "negotiations": negotiation_count or 0,
        },
    }


@router.post(
    "/v1/demo/deals",
    status_code=status.HTTP_201_CREATED,
    tags=["marketplace"],
)
async def create_demo_deal(
    body: DemoDealCreate,
    redis: ArqRedis = Depends(get_redis),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    property_ = await session.get(Property, body.property_id)
    if property_ is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Property not found")

    party = Party(
        name=body.human_name,
        kind="individual",
        email=body.human_email,
        metadata_={"source": "demo_ui"},
    )
    session.add(party)
    await session.flush()
    boundary = (
        {"price_ceiling": body.price_limit, "price_floor": None}
        if body.role == AgentRole.BUYER
        else {"price_floor": body.price_limit, "price_ceiling": None}
    )
    agent = AgentProfile(
        party_id=party.id,
        name=body.agent_name,
        role=body.role,
        patience=body.patience,
        aggressiveness=body.aggressiveness,
        strategy={**body.strategy, "source": "demo_ui"},
        **boundary,
    )
    session.add(agent)
    await session.flush()

    seeded_agents = list(
        await session.scalars(
            select(AgentProfile).where(AgentProfile.enabled.is_(True)).order_by(AgentProfile.name)
        )
    )
    buyers = [
        candidate
        for candidate in seeded_agents
        if candidate.role == AgentRole.BUYER
        and candidate.id != agent.id
        and candidate.strategy.get("seeded")
    ]
    sellers = [
        candidate
        for candidate in seeded_agents
        if candidate.role == AgentRole.SELLER
        and candidate.id != agent.id
        and candidate.strategy.get("seeded")
    ]
    participants = [agent]
    if body.role == AgentRole.BUYER:
        participants.extend(buyers[: body.competitor_count])
        listing_agent_id = property_.custom_metadata.get("listing_agent_id")
        listing_agent = next(
            (candidate for candidate in sellers if candidate.id == listing_agent_id),
            sellers[0] if sellers else None,
        )
        if listing_agent:
            participants.append(listing_agent)
    else:
        participants.extend(buyers[: body.competitor_count + 1])
    if not any(candidate.role == AgentRole.BUYER for candidate in participants) or not any(
        candidate.role == AgentRole.SELLER for candidate in participants
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Seeded marketplace needs at least one buyer and seller; run the seed command",
        )

    negotiation = Negotiation(
        property_id=property_.id,
        created_by_party_id=party.id,
        title=f"Live deal — {property_.address_line1}",
        status=NegotiationStatus.ACTIVE,
        max_rounds=body.max_rounds,
        rules={"source": "demo_ui", "human_agent_id": agent.id},
    )
    session.add(negotiation)
    await session.flush()
    participant_rows = []
    for candidate in participants:
        participant = NegotiationParticipant(
            negotiation_id=negotiation.id,
            agent_id=candidate.id,
            side=candidate.role,
            status=ParticipantStatus.ACTIVE,
            is_primary=candidate.id == agent.id,
        )
        session.add(participant)
        participant_rows.append(participant)
    await session.flush()
    await append_event(
        session,
        negotiation.id,
        "negotiation.created",
        {
            "source": "demo_ui",
            "property_id": property_.id,
            "agent_count": len(participants),
        },
    )
    await append_event(session, negotiation.id, "negotiation.started")
    await session.commit()

    jobs = []
    for participant in participant_rows:
        if participant.side == AgentRole.BUYER:
            if job_id := await enqueue_turn(redis, negotiation.id, participant.id):
                jobs.append(job_id)
    result = await negotiation_view(session, negotiation.id)
    result["demo"] = {
        "human_party_id": party.id,
        "human_agent_id": agent.id,
        "queued_jobs": jobs,
    }
    return result


@router.post("/v1/negotiations", status_code=status.HTTP_201_CREATED, tags=["negotiations"])
async def create_negotiation(
    body: NegotiationCreate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    if await session.get(Property, body.property_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Property not found")
    if await session.get(Party, body.created_by_party_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Creating party not found")
    agents = list(
        await session.scalars(select(AgentProfile).where(AgentProfile.id.in_(set(body.agent_ids))))
    )
    if len(agents) != len(set(body.agent_ids)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "One or more agents not found")
    roles = {agent.role for agent in agents}
    if not {AgentRole.BUYER, AgentRole.SELLER}.issubset(roles):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "A negotiation needs at least one buyer agent and one seller agent",
        )

    negotiation = Negotiation(
        property_id=body.property_id,
        created_by_party_id=body.created_by_party_id,
        title=body.title,
        max_rounds=body.max_rounds,
        expires_at=body.expires_at,
        rules=body.rules,
        status=NegotiationStatus.DRAFT,
    )
    session.add(negotiation)
    await session.flush()
    for agent in agents:
        session.add(
            NegotiationParticipant(
                negotiation_id=negotiation.id,
                agent_id=agent.id,
                side=agent.role,
                status=ParticipantStatus.ACTIVE,
            )
        )
    await session.flush()
    await append_event(
        session,
        negotiation.id,
        "negotiation.created",
        {"agent_count": len(agents), "property_id": body.property_id},
    )
    await session.commit()
    return await negotiation_view(session, negotiation.id)


@router.post("/v1/negotiations/{negotiation_id}/participants", tags=["negotiations"])
async def add_participant(
    negotiation_id: str,
    body: AgentJoin,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    negotiation = await lock_negotiation(session, negotiation_id)
    if negotiation.status not in (NegotiationStatus.DRAFT, NegotiationStatus.ACTIVE):
        raise HTTPException(status.HTTP_409_CONFLICT, "Negotiation no longer accepts participants")
    agent = await session.get(AgentProfile, body.agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")
    existing = await session.scalar(
        select(NegotiationParticipant).where(
            NegotiationParticipant.negotiation_id == negotiation_id,
            NegotiationParticipant.agent_id == agent.id,
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Agent already participates")
    participant = NegotiationParticipant(
        negotiation_id=negotiation_id,
        agent_id=agent.id,
        side=agent.role,
        status=ParticipantStatus.ACTIVE,
    )
    session.add(participant)
    await session.flush()
    await append_event(
        session,
        negotiation_id,
        "participant.joined",
        {"agent_id": agent.id, "side": agent.role},
        participant.id,
    )
    await session.commit()
    return record(participant)


@router.post("/v1/negotiations/{negotiation_id}/start", tags=["negotiations"])
async def start_negotiation(
    negotiation_id: str,
    redis: ArqRedis = Depends(get_redis),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    negotiation = await lock_negotiation(session, negotiation_id)
    if negotiation.status != NegotiationStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a draft negotiation can be started")
    negotiation.status = NegotiationStatus.ACTIVE
    await append_event(session, negotiation.id, "negotiation.started")
    buyers = list(
        await session.scalars(
            select(NegotiationParticipant).where(
                NegotiationParticipant.negotiation_id == negotiation.id,
                NegotiationParticipant.side == AgentRole.BUYER,
                NegotiationParticipant.status == ParticipantStatus.ACTIVE,
            )
        )
    )
    await session.commit()
    jobs = [await enqueue_turn(redis, negotiation.id, buyer.id) for buyer in buyers]
    return {"negotiation_id": negotiation.id, "status": negotiation.status, "job_ids": jobs}


@router.post(
    "/v1/negotiations/{negotiation_id}/turns",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["negotiations"],
)
async def request_turn(
    negotiation_id: str,
    body: TurnRequest,
    redis: ArqRedis = Depends(get_redis),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    participant = await session.get(NegotiationParticipant, body.participant_id)
    if participant is None or participant.negotiation_id != negotiation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Participant not found")
    job_id = await enqueue_turn(redis, negotiation_id, participant.id)
    return {"job_id": job_id, "queued": job_id is not None}


@router.post(
    "/v1/negotiations/{negotiation_id}/actions",
    status_code=status.HTTP_201_CREATED,
    tags=["approvals"],
)
async def propose_manual_action(
    negotiation_id: str,
    body: ActionCreate,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    proposal = await create_proposal(
        session,
        negotiation_id,
        body.participant_id,
        body.kind,
        body.model_dump(mode="json")["payload"],
        body.rationale,
    )
    await session.commit()
    await session.refresh(proposal)
    return record(proposal)


@router.post("/v1/actions/{proposal_id}/decision", tags=["approvals"])
async def decide_action(
    proposal_id: str,
    body: ActionDecision,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    proposal = await decide_proposal(
        session,
        proposal_id,
        body.approved,
        body.decided_by_party_id,
        body.note,
    )
    participant = await session.get(NegotiationParticipant, proposal.participant_id)
    negotiation = await session.get(Negotiation, proposal.negotiation_id)
    await session.commit()

    jobs: list[str] = []
    redis = getattr(request.app.state, "redis", None)
    if (
        redis
        and proposal.status == ActionStatus.EXECUTED
        and negotiation
        and negotiation.status == NegotiationStatus.ACTIVE
        and participant
    ):
        opponents = list(
            await session.scalars(
                select(NegotiationParticipant).where(
                    NegotiationParticipant.negotiation_id == negotiation.id,
                    NegotiationParticipant.side != participant.side,
                    NegotiationParticipant.status == ParticipantStatus.ACTIVE,
                )
            )
        )
        for opponent in opponents:
            if job_id := await enqueue_turn(redis, negotiation.id, opponent.id):
                jobs.append(job_id)
    await session.refresh(proposal)
    result = record(proposal)
    result["queued_opponent_turns"] = jobs
    return result


@router.get("/v1/negotiations/{negotiation_id}", tags=["negotiations"])
async def get_negotiation(
    negotiation_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    return await negotiation_view(session, negotiation_id)


@router.get("/v1/negotiations/{negotiation_id}/events", tags=["audit"])
async def get_events(
    negotiation_id: str, session: AsyncSession = Depends(get_session)
) -> list[dict[str, Any]]:
    if await session.get(Negotiation, negotiation_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Negotiation not found")
    events = await session.scalars(
        select(NegotiationEvent)
        .where(NegotiationEvent.negotiation_id == negotiation_id)
        .order_by(NegotiationEvent.sequence)
    )
    return [record(event) for event in events]


@router.get("/v1/negotiations/{negotiation_id}/approvals", tags=["approvals"])
async def get_pending_approvals(
    negotiation_id: str, session: AsyncSession = Depends(get_session)
) -> list[dict[str, Any]]:
    proposals = await session.scalars(
        select(ActionProposal)
        .where(
            ActionProposal.negotiation_id == negotiation_id,
            ActionProposal.status == ActionStatus.PENDING_APPROVAL,
        )
        .order_by(ActionProposal.requested_at)
    )
    return [record(proposal) for proposal in proposals]


@router.get("/v1/documents/{document_id}", tags=["documents"])
async def get_document(
    document_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return record(document)


async def negotiation_view(session: AsyncSession, negotiation_id: str) -> dict[str, Any]:
    negotiation = await session.get(Negotiation, negotiation_id)
    if negotiation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Negotiation not found")

    async def rows(model: Any, order_by: Any | None = None) -> list[dict[str, Any]]:
        statement = select(model).where(model.negotiation_id == negotiation_id)
        if order_by is not None:
            statement = statement.order_by(order_by)
        return [record(item) for item in await session.scalars(statement)]

    result = record(negotiation)
    result["participants"] = await rows(NegotiationParticipant, NegotiationParticipant.created_at)
    result["offers"] = await rows(Offer, Offer.created_at)
    result["messages"] = await rows(Message, Message.created_at)
    result["actions"] = await rows(ActionProposal, ActionProposal.requested_at)
    result["documents"] = await rows(Document, Document.created_at)
    return result
