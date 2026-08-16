from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import ActionKind, AgentRole, OfferStatus
from app.models import AgentProfile, Negotiation, NegotiationParticipant, Offer, Property


@dataclass(frozen=True)
class AgentDecision:
    kind: ActionKind
    payload: dict[str, Any]
    rationale: str


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class MockNegotiator:
    """Deterministic policy used locally and in tests.

    The interface intentionally returns a typed decision instead of mutating state. A
    LangGraph/OpenAI/Anthropic adapter can implement the same contract later.
    """

    async def decide(
        self,
        session: AsyncSession,
        negotiation: Negotiation,
        participant: NegotiationParticipant,
        agent: AgentProfile,
        property_: Property,
    ) -> AgentDecision | None:
        latest = await session.scalar(
            select(Offer)
            .where(
                Offer.negotiation_id == negotiation.id,
                Offer.status == OfferStatus.ACTIVE,
            )
            .order_by(Offer.created_at.desc(), Offer.id.desc())
            .limit(1)
        )
        if latest and latest.participant_id == participant.id:
            return None
        if agent.role == AgentRole.BUYER:
            return self._buyer_decision(agent, property_, latest)
        return self._seller_decision(agent, property_, latest)

    def _buyer_decision(
        self, agent: AgentProfile, property_: Property, latest: Offer | None
    ) -> AgentDecision:
        ceiling = agent.price_ceiling or money(property_.list_price * Decimal("1.02"))
        if latest is None:
            factor = (
                Decimal("0.88")
                + Decimal(100 - agent.aggressiveness) * Decimal("0.0003")
                + Decimal(100 - agent.patience) * Decimal("0.0002")
            )
            amount = min(ceiling, money(property_.list_price * factor))
            return AgentDecision(
                ActionKind.MAKE_OFFER,
                {
                    "amount": str(amount),
                    "currency": property_.currency,
                    **self._buyer_terms(agent, amount),
                },
                f"Opening at {factor:.1%} of list; ceiling remains confidential.",
            )

        if latest.amount <= ceiling:
            return AgentDecision(
                ActionKind.ACCEPT_OFFER,
                {"offer_id": latest.id},
                "The counter is within the human-configured buyer ceiling.",
            )

        concession = Decimal("0.25") + Decimal(100 - agent.patience) * Decimal("0.003")
        anchor = min(ceiling, property_.list_price)
        amount = money(anchor + (min(latest.amount, ceiling) - anchor) * concession)
        amount = min(amount, ceiling)
        return AgentDecision(
            ActionKind.COUNTER_OFFER,
            {
                "amount": str(amount),
                "currency": property_.currency,
                "supersedes_offer_id": latest.id,
                **self._buyer_terms(agent, amount),
            },
            (
                "Countering without exceeding the buyer's hard ceiling; "
                "patience controls concession size."
            ),
        )

    def _seller_decision(
        self, agent: AgentProfile, property_: Property, latest: Offer | None
    ) -> AgentDecision:
        if latest is None:
            return AgentDecision(
                ActionKind.ASK_QUESTION,
                {"body": "Please provide price, financing method, and target closing date."},
                "No buyer offer is active yet; request the minimum decision inputs.",
            )

        floor = agent.price_floor or money(property_.list_price * Decimal("0.90"))
        target_factor = Decimal("0.92") + Decimal(agent.aggressiveness) * Decimal("0.0006")
        acceptance_target = max(floor, money(property_.list_price * target_factor))
        if latest.amount >= acceptance_target:
            return AgentDecision(
                ActionKind.ACCEPT_OFFER,
                {"offer_id": latest.id},
                "Offer meets the seller floor and the strategy-adjusted acceptance target.",
            )

        concession = Decimal("0.45") + Decimal(agent.aggressiveness) * Decimal("0.003")
        counter = money(latest.amount + (property_.list_price - latest.amount) * concession)
        counter = max(counter, floor)
        return AgentDecision(
            ActionKind.COUNTER_OFFER,
            {
                "amount": str(counter),
                "currency": property_.currency,
                "supersedes_offer_id": latest.id,
                "earnest_money": str(latest.earnest_money) if latest.earnest_money else None,
                "financing": latest.financing,
                "closing_date": str(latest.closing_date) if latest.closing_date else None,
                "contingencies": latest.contingencies,
            },
            (
                "Counter stays above the seller floor; aggressiveness controls "
                "how strongly list price is defended."
            ),
        )

    def _buyer_terms(self, agent: AgentProfile, amount: Decimal) -> dict[str, Any]:
        financing = agent.strategy.get("financing", "conventional")
        closing_days = int(agent.strategy.get("closing_days", 30))
        earnest_pct = Decimal(str(agent.strategy.get("earnest_money_pct", 2))) / Decimal("100")
        posture = agent.strategy.get("contingency_posture", "balanced")
        contingencies = {
            "strict": ["inspection", "financing", "appraisal"],
            "balanced": ["inspection", "financing"],
            "flexible": ["inspection"],
        }.get(posture, ["inspection", "financing"])
        if financing == "cash":
            contingencies = [item for item in contingencies if item != "financing"]
        return {
            "earnest_money": str(money(amount * earnest_pct)),
            "financing": financing,
            "closing_date": str(date.today() + timedelta(days=closing_days)),
            "contingencies": contingencies,
            "terms": {"contingency_posture": posture},
        }


def get_negotiator(provider: str) -> MockNegotiator:
    if provider != "mock":
        raise NotImplementedError(
            f"LLM_PROVIDER={provider!r} is reserved but not wired in this first local slice"
        )
    return MockNegotiator()
