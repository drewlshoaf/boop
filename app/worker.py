from typing import Any

from arq.connections import RedisSettings
from fastapi import HTTPException
from sqlalchemy import select

from app.agents import get_negotiator
from app.config import get_settings
from app.db import SessionLocal
from app.domain import ParticipantStatus
from app.models import AgentProfile, Negotiation, NegotiationParticipant, Property
from app.services import create_proposal


async def run_agent_turn(
    ctx: dict[str, Any], negotiation_id: str, participant_id: str
) -> dict[str, Any]:
    settings = get_settings()
    async with SessionLocal() as session:
        participant = await session.scalar(
            select(NegotiationParticipant).where(
                NegotiationParticipant.id == participant_id,
                NegotiationParticipant.negotiation_id == negotiation_id,
                NegotiationParticipant.status == ParticipantStatus.ACTIVE,
            )
        )
        negotiation = await session.get(Negotiation, negotiation_id)
        if participant is None or negotiation is None:
            return {"status": "skipped", "reason": "participant or negotiation not found"}
        agent = await session.get(AgentProfile, participant.agent_id)
        property_ = await session.get(Property, negotiation.property_id)
        if agent is None or property_ is None or not agent.enabled:
            return {"status": "skipped", "reason": "agent disabled or property not found"}

        decision = await get_negotiator(settings.llm_provider).decide(
            session, negotiation, participant, agent, property_
        )
        if decision is None:
            return {"status": "skipped", "reason": "agent is waiting for the other side"}
        try:
            proposal = await create_proposal(
                session,
                negotiation.id,
                participant.id,
                decision.kind,
                decision.payload,
                decision.rationale,
            )
        except HTTPException as exc:
            await session.rollback()
            return {"status": "skipped", "reason": str(exc.detail)}
        await session.commit()
        return {"status": "pending_human_approval", "proposal_id": proposal.id}


class WorkerSettings:
    functions = [run_agent_turn]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 20
    job_timeout = 60
    keep_result = 3600
