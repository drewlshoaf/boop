import hashlib
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import (
    ActionKind,
    ActionStatus,
    MessageKind,
    NegotiationStatus,
    OfferKind,
    OfferStatus,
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
from app.schemas import DocumentRequestPayload, MessagePayload, OfferPayload, OfferReferencePayload


async def lock_negotiation(session: AsyncSession, negotiation_id: str) -> Negotiation:
    negotiation = await session.scalar(
        select(Negotiation).where(Negotiation.id == negotiation_id).with_for_update()
    )
    if negotiation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Negotiation not found")
    return negotiation


async def append_event(
    session: AsyncSession,
    negotiation_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
    participant_id: str | None = None,
    action_proposal_id: str | None = None,
) -> NegotiationEvent:
    last_sequence = await session.scalar(
        select(func.max(NegotiationEvent.sequence)).where(
            NegotiationEvent.negotiation_id == negotiation_id
        )
    )
    event = NegotiationEvent(
        negotiation_id=negotiation_id,
        sequence=(last_sequence or 0) + 1,
        event_type=event_type,
        participant_id=participant_id,
        action_proposal_id=action_proposal_id,
        payload=payload or {},
    )
    session.add(event)
    await session.flush()
    return event


async def create_proposal(
    session: AsyncSession,
    negotiation_id: str,
    participant_id: str,
    kind: ActionKind,
    payload: dict[str, Any],
    rationale: str,
) -> ActionProposal:
    negotiation = await lock_negotiation(session, negotiation_id)
    document_after_close = kind == ActionKind.PRODUCE_DOCUMENT and negotiation.status != (
        NegotiationStatus.DRAFT
    )
    if negotiation.status != NegotiationStatus.ACTIVE and not document_after_close:
        raise HTTPException(status.HTTP_409_CONFLICT, "Negotiation is not active")
    if kind != ActionKind.PRODUCE_DOCUMENT and negotiation.round_number >= negotiation.max_rounds:
        negotiation.status = NegotiationStatus.EXPIRED
        await append_event(session, negotiation.id, "negotiation.max_rounds_reached")
        raise HTTPException(status.HTTP_409_CONFLICT, "Negotiation reached its round limit")

    participant = await session.get(NegotiationParticipant, participant_id)
    if (
        participant is None
        or participant.negotiation_id != negotiation_id
        or participant.status != ParticipantStatus.ACTIVE
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active participant not found")

    pending = await session.scalar(
        select(ActionProposal.id).where(
            ActionProposal.participant_id == participant_id,
            ActionProposal.status == ActionStatus.PENDING_APPROVAL,
        )
    )
    if pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Participant already has a pending action")

    proposal = ActionProposal(
        negotiation_id=negotiation_id,
        participant_id=participant_id,
        kind=kind,
        payload=payload,
        rationale=rationale,
        status=ActionStatus.PENDING_APPROVAL,
    )
    session.add(proposal)
    await session.flush()
    await append_event(
        session,
        negotiation_id,
        "action.proposed",
        {"kind": kind, "rationale": rationale},
        participant_id,
        proposal.id,
    )
    return proposal


async def decide_proposal(
    session: AsyncSession,
    proposal_id: str,
    approved: bool,
    decided_by_party_id: str,
    note: str | None,
) -> ActionProposal:
    proposal = await session.scalar(
        select(ActionProposal).where(ActionProposal.id == proposal_id).with_for_update()
    )
    if proposal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action proposal not found")
    if proposal.status != ActionStatus.PENDING_APPROVAL:
        raise HTTPException(status.HTTP_409_CONFLICT, "Action proposal has already been decided")

    negotiation = await lock_negotiation(session, proposal.negotiation_id)
    participant = await session.get(NegotiationParticipant, proposal.participant_id)
    agent = await session.get(AgentProfile, participant.agent_id if participant else "")
    if participant is None or agent is None or agent.party_id != decided_by_party_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the human or organization that owns this agent may decide its action",
        )
    if await session.get(Party, decided_by_party_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Decision party not found")

    now = datetime.now(UTC)
    proposal.decided_at = now
    proposal.decided_by_party_id = decided_by_party_id
    proposal.decision_note = note
    if not approved:
        proposal.status = ActionStatus.DECLINED
        await append_event(
            session,
            negotiation.id,
            "action.declined",
            {"kind": proposal.kind, "note": note},
            participant.id,
            proposal.id,
        )
        return proposal

    proposal.status = ActionStatus.APPROVED
    await append_event(
        session,
        negotiation.id,
        "action.approved",
        {"kind": proposal.kind, "note": note},
        participant.id,
        proposal.id,
    )
    try:
        await execute_proposal(session, negotiation, participant, proposal)
    except HTTPException as exc:
        proposal.status = ActionStatus.FAILED
        proposal.failure_reason = str(exc.detail)
        await append_event(
            session,
            negotiation.id,
            "action.failed",
            {"kind": proposal.kind, "reason": proposal.failure_reason},
            participant.id,
            proposal.id,
        )
        return proposal
    proposal.status = ActionStatus.EXECUTED
    proposal.executed_at = datetime.now(UTC)
    return proposal


async def execute_proposal(
    session: AsyncSession,
    negotiation: Negotiation,
    participant: NegotiationParticipant,
    proposal: ActionProposal,
) -> None:
    kind = ActionKind(proposal.kind)
    if kind in (ActionKind.MAKE_OFFER, ActionKind.COUNTER_OFFER):
        await execute_offer(session, negotiation, participant, proposal, kind)
    elif kind in (ActionKind.ACCEPT_OFFER, ActionKind.REJECT_OFFER):
        await execute_offer_resolution(session, negotiation, participant, proposal, kind)
    elif kind in (ActionKind.ASK_QUESTION, ActionKind.ANSWER_QUESTION):
        await execute_message(session, negotiation, participant, proposal, kind)
    elif kind == ActionKind.PRODUCE_DOCUMENT:
        await execute_document(session, negotiation, proposal)
    elif kind == ActionKind.WITHDRAW:
        participant.status = ParticipantStatus.WITHDRAWN
        await append_event(
            session,
            negotiation.id,
            "participant.withdrawn",
            participant_id=participant.id,
            action_proposal_id=proposal.id,
        )
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unsupported action")


async def execute_offer(
    session: AsyncSession,
    negotiation: Negotiation,
    participant: NegotiationParticipant,
    proposal: ActionProposal,
    kind: ActionKind,
) -> None:
    data = OfferPayload.model_validate(proposal.payload)
    superseded: Offer | None = None
    if data.supersedes_offer_id:
        superseded = await session.get(Offer, data.supersedes_offer_id)
        if (
            superseded is None
            or superseded.negotiation_id != negotiation.id
            or superseded.status != OfferStatus.ACTIVE
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, "Offer being countered is not active")
        other = await session.get(NegotiationParticipant, superseded.participant_id)
        if other and other.side == participant.side:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Cannot counter an offer from the same side"
            )
        superseded.status = OfferStatus.SUPERSEDED
        superseded.resolved_at = datetime.now(UTC)
    elif kind == ActionKind.COUNTER_OFFER:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Counteroffer needs supersedes_offer_id"
        )

    offer = Offer(
        negotiation_id=negotiation.id,
        participant_id=participant.id,
        action_proposal_id=proposal.id,
        supersedes_offer_id=data.supersedes_offer_id,
        kind=OfferKind.COUNTER if kind == ActionKind.COUNTER_OFFER else OfferKind.INITIAL,
        amount=data.amount,
        currency=data.currency.upper(),
        earnest_money=data.earnest_money,
        financing=data.financing,
        closing_date=data.closing_date,
        contingencies=data.contingencies,
        terms=data.terms,
        status=OfferStatus.ACTIVE,
    )
    session.add(offer)
    negotiation.round_number += 1
    await session.flush()
    await append_event(
        session,
        negotiation.id,
        "offer.countered" if kind == ActionKind.COUNTER_OFFER else "offer.made",
        {
            "offer_id": offer.id,
            "amount": str(offer.amount),
            "currency": offer.currency,
            "supersedes_offer_id": offer.supersedes_offer_id,
        },
        participant.id,
        proposal.id,
    )


async def execute_offer_resolution(
    session: AsyncSession,
    negotiation: Negotiation,
    participant: NegotiationParticipant,
    proposal: ActionProposal,
    kind: ActionKind,
) -> None:
    data = OfferReferencePayload.model_validate(proposal.payload)
    offer = await session.get(Offer, data.offer_id)
    if (
        offer is None
        or offer.negotiation_id != negotiation.id
        or offer.status != OfferStatus.ACTIVE
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Referenced offer is not active")
    offer_participant = await session.get(NegotiationParticipant, offer.participant_id)
    if offer_participant and offer_participant.side == participant.side:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Cannot accept or reject an offer from the same side"
        )

    now = datetime.now(UTC)
    offer.resolved_at = now
    if kind == ActionKind.ACCEPT_OFFER:
        offer.status = OfferStatus.ACCEPTED
        negotiation.status = NegotiationStatus.AGREEMENT_REACHED
        await append_event(
            session,
            negotiation.id,
            "offer.accepted",
            {"offer_id": offer.id, "amount": str(offer.amount), "currency": offer.currency},
            participant.id,
            proposal.id,
        )
        await append_event(
            session,
            negotiation.id,
            "negotiation.agreement_reached",
            {"accepted_offer_id": offer.id},
            participant.id,
            proposal.id,
        )
    else:
        offer.status = OfferStatus.REJECTED
        await append_event(
            session,
            negotiation.id,
            "offer.rejected",
            {"offer_id": offer.id},
            participant.id,
            proposal.id,
        )


async def execute_message(
    session: AsyncSession,
    negotiation: Negotiation,
    participant: NegotiationParticipant,
    proposal: ActionProposal,
    kind: ActionKind,
) -> None:
    data = MessagePayload.model_validate(proposal.payload)
    message = Message(
        negotiation_id=negotiation.id,
        participant_id=participant.id,
        action_proposal_id=proposal.id,
        kind=MessageKind.QUESTION if kind == ActionKind.ASK_QUESTION else MessageKind.ANSWER,
        body=data.body,
        in_reply_to_id=data.in_reply_to_id,
    )
    session.add(message)
    await session.flush()
    await append_event(
        session,
        negotiation.id,
        "message.asked" if kind == ActionKind.ASK_QUESTION else "message.answered",
        {"message_id": message.id, "body": message.body},
        participant.id,
        proposal.id,
    )


async def execute_document(
    session: AsyncSession, negotiation: Negotiation, proposal: ActionProposal
) -> None:
    data = DocumentRequestPayload.model_validate(proposal.payload)
    property_ = await session.get(Property, negotiation.property_id)
    offers = list(
        await session.scalars(
            select(Offer)
            .where(Offer.negotiation_id == negotiation.id)
            .order_by(Offer.created_at, Offer.id)
        )
    )
    version = (
        await session.scalar(
            select(func.max(Document.version)).where(
                Document.negotiation_id == negotiation.id, Document.kind == data.kind
            )
        )
        or 0
    ) + 1
    lines = [
        f"# {data.kind.value.replace('_', ' ').title()}",
        "",
        f"**Negotiation:** {negotiation.title}",
        (
            f"**Property:** {property_.address_line1}, {property_.city}, "
            f"{property_.region} {property_.postal_code}"
        ),
        f"**Status:** {negotiation.status}",
        f"**Generated:** {datetime.now(UTC).isoformat()}",
        "",
        "## Offer history",
        "",
    ]
    if offers:
        lines.extend(
            f"- {offer.created_at}: {offer.currency} {offer.amount:,.2f} — {offer.status}"
            for offer in offers
        )
    else:
        lines.append("- No offers recorded.")
    lines.extend(
        [
            "",
            "## Notice",
            "",
            (
                "This system-generated negotiation record is not legal advice "
                "or a binding purchase agreement."
            ),
        ]
    )
    content = "\n".join(lines)
    document = Document(
        negotiation_id=negotiation.id,
        action_proposal_id=proposal.id,
        kind=data.kind,
        title=f"{negotiation.title} — {data.kind.value.replace('_', ' ').title()}",
        content_markdown=content,
        sha256=hashlib.sha256(content.encode()).hexdigest(),
        version=version,
        metadata_={"generator": "boop-template-v1"},
    )
    session.add(document)
    await session.flush()
    await append_event(
        session,
        negotiation.id,
        "document.produced",
        {"document_id": document.id, "kind": document.kind, "sha256": document.sha256},
        participant_id=proposal.participant_id,
        action_proposal_id=proposal.id,
    )
