from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain import AgentRole
from app.schemas import AgentCreate, PropertyCreate


def test_agent_scales_are_bounded():
    with pytest.raises(ValidationError):
        AgentCreate(
            party_id="party",
            name="Too aggressive",
            role=AgentRole.BUYER,
            patience=50,
            aggressiveness=101,
            price_ceiling=Decimal("500000"),
        )


def test_property_accepts_rich_metadata():
    value = PropertyCreate(
        property_type="townhouse",
        address_line1="10 State St",
        city="Albany",
        region="NY",
        postal_code="12207",
        list_price=Decimal("750000"),
        bedrooms=Decimal("4"),
        bathrooms=Decimal("2.5"),
        interior_sqft=2600,
        lot_sqft=4000,
        restrictions=[{"type": "historic_district"}],
        features=["solar", "garden"],
        valuation={"appraisal": 745000, "confidence": 0.8},
        custom_metadata={"school_district": "Albany"},
    )
    assert value.bathrooms == Decimal("2.5")
    assert value.valuation["confidence"] == 0.8
