import asyncio
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.domain import AgentRole, PropertyStatus
from app.models import AgentProfile, Party, Property

BUYERS = [
    ("Demo Buyer", "buyer@example.test", "Harbor Scout", 70, 55, "975000", "conventional"),
    ("Avery Morgan", "avery@boop.demo", "Avery's Closer", 82, 42, "1225000", "cash"),
    ("Noah Williams", "noah@boop.demo", "Northstar Buyer", 48, 76, "2100000", "conventional"),
    ("Emma Thompson", "emma@boop.demo", "Measured Move", 91, 30, "875000", "conventional"),
    ("Liam Park", "liam@boop.demo", "Park Place AI", 63, 68, "1650000", "cash"),
    ("Olivia Brooks", "olivia@boop.demo", "Brick & Logic", 74, 51, "1450000", "jumbo"),
    ("Mateo Rivera", "mateo@boop.demo", "Riverview Bidder", 38, 84, "925000", "FHA"),
    ("Isabella Reed", "isabella@boop.demo", "Patient Capital", 95, 36, "2600000", "cash"),
    ("James Kim", "james@boop.demo", "Keystone Agent", 58, 64, "1180000", "conventional"),
    ("Mia Carter", "mia@boop.demo", "Mia's Market Maker", 67, 59, "1980000", "jumbo"),
    ("Henry Adams", "henry@boop.demo", "Steady Hand", 86, 44, "1325000", "conventional"),
    ("Amara Johnson", "amara@boop.demo", "Open Door Agent", 52, 72, "1725000", "cash"),
]

SELLERS = [
    ("Demo Seller", "seller@example.test", "Market Street Desk", 60, 65, "900000"),
    ("Maya Chen", "maya@boop.demo", "Chen Listing Agent", 78, 72, "1980000"),
    ("Lucas Bennett", "lucas@boop.demo", "Bennett Home Desk", 44, 80, "715000"),
    ("Sofia Ramirez", "sofia@boop.demo", "Pacific Seller AI", 67, 61, "1215000"),
    ("Daniel Okafor", "daniel@boop.demo", "Maple Negotiator", 88, 48, "1080000"),
    ("Priya Shah", "priya@boop.demo", "Waterline Agent", 56, 75, "1475000"),
    ("Ethan Walsh", "ethan@boop.demo", "Ocean Offer Desk", 71, 66, "1790000"),
    ("Grace Lee", "grace@boop.demo", "Beacon Seller", 84, 58, "2250000"),
]

PROPERTIES: list[dict[str, Any]] = [
    {
        "external_ref": "DEMO-001",
        "seller": 0,
        "property_type": "condominium",
        "address_line1": "123 Market Street",
        "city": "Brooklyn",
        "region": "NY",
        "postal_code": "11201",
        "list_price": "1000000",
        "bedrooms": "2",
        "bathrooms": "2",
        "interior_sqft": 1250,
        "floor_number": 8,
        "total_floors": 12,
        "year_built": 2018,
        "hoa_monthly": "980",
        "annual_taxes": "14200",
        "features": ["Doorman", "Roof deck", "In-unit laundry", "Parking"],
        "restrictions": [{"type": "rental", "detail": "12-month minimum lease"}],
        "description": "Sunlit corner residence with skyline views and a private parking space.",
    },
    {
        "external_ref": "BOOP-NYC-055",
        "seller": 1,
        "property_type": "loft",
        "address_line1": "55 Warren Street",
        "city": "New York",
        "region": "NY",
        "postal_code": "10007",
        "list_price": "2150000",
        "bedrooms": "2",
        "bathrooms": "2",
        "interior_sqft": 1680,
        "floor_number": 4,
        "total_floors": 6,
        "year_built": 1915,
        "hoa_monthly": "1460",
        "annual_taxes": "24800",
        "features": ["13-foot ceilings", "Freight elevator", "Chef's kitchen", "Keyed elevator"],
        "restrictions": [{"type": "historic", "detail": "Landmark exterior controls"}],
        "description": (
            "A restored Tribeca loft with original columns and gallery-scale proportions."
        ),
    },
    {
        "external_ref": "BOOP-AUS-018",
        "seller": 2,
        "property_type": "single_family",
        "address_line1": "18 Willow Court",
        "city": "Austin",
        "region": "TX",
        "postal_code": "78704",
        "list_price": "785000",
        "bedrooms": "3",
        "bathrooms": "2.5",
        "interior_sqft": 1960,
        "lot_sqft": 7200,
        "year_built": 2011,
        "annual_taxes": "12600",
        "features": ["Solar array", "Screened porch", "EV charger", "Native garden"],
        "restrictions": [],
        "description": "Energy-smart Bouldin home wrapped around a shaded courtyard.",
    },
    {
        "external_ref": "BOOP-SF-940",
        "seller": 3,
        "property_type": "condominium",
        "address_line1": "940 Pacific Avenue",
        "city": "San Francisco",
        "region": "CA",
        "postal_code": "94133",
        "list_price": "1350000",
        "bedrooms": "2",
        "bathrooms": "2",
        "interior_sqft": 1180,
        "floor_number": 5,
        "total_floors": 7,
        "year_built": 2008,
        "hoa_monthly": "1125",
        "annual_taxes": "17100",
        "features": ["Bay views", "Private balcony", "Bike room", "Deeded parking"],
        "restrictions": [{"type": "rental", "detail": "25% rental cap"}],
        "description": "North Beach calm above the city with Bay and Coit Tower views.",
    },
    {
        "external_ref": "BOOP-NJ-027",
        "seller": 4,
        "property_type": "single_family",
        "address_line1": "27 Maple Lane",
        "city": "Montclair",
        "region": "NJ",
        "postal_code": "07042",
        "list_price": "1180000",
        "bedrooms": "4",
        "bathrooms": "3.5",
        "interior_sqft": 3180,
        "lot_sqft": 10800,
        "year_built": 1928,
        "annual_taxes": "22600",
        "features": ["Library", "Finished basement", "Two-car garage", "Mature gardens"],
        "restrictions": [],
        "description": "Renovated Tudor character, a deep garden, and an easy train commute.",
    },
    {
        "external_ref": "BOOP-BK-081",
        "seller": 5,
        "property_type": "loft",
        "address_line1": "81 Water Street",
        "city": "Brooklyn",
        "region": "NY",
        "postal_code": "11201",
        "list_price": "1600000",
        "bedrooms": "2",
        "bathrooms": "2",
        "interior_sqft": 1425,
        "floor_number": 6,
        "total_floors": 8,
        "year_built": 1908,
        "hoa_monthly": "1210",
        "annual_taxes": "16800",
        "features": ["Bridge views", "Exposed brick", "Concierge", "Common roof terrace"],
        "restrictions": [{"type": "pets", "detail": "Board approval for more than two pets"}],
        "description": "DUMBO warehouse bones, cinematic bridge views, and quiet modern finishes.",
    },
    {
        "external_ref": "BOOP-MIA-302",
        "seller": 6,
        "property_type": "condominium",
        "address_line1": "302 Ocean Drive",
        "city": "Miami Beach",
        "region": "FL",
        "postal_code": "33139",
        "list_price": "1950000",
        "bedrooms": "3",
        "bathrooms": "3",
        "interior_sqft": 1840,
        "floor_number": 12,
        "total_floors": 16,
        "year_built": 2020,
        "hoa_monthly": "1840",
        "annual_taxes": "28400",
        "features": ["Ocean frontage", "Private elevator", "Pool cabana", "Valet"],
        "restrictions": [{"type": "rental", "detail": "Two leases per year"}],
        "description": "Direct ocean living with a private arrival and sunrise terrace.",
    },
    {
        "external_ref": "BOOP-CHI-1444",
        "seller": 2,
        "property_type": "townhouse",
        "address_line1": "1444 West Augusta Boulevard",
        "city": "Chicago",
        "region": "IL",
        "postal_code": "60642",
        "list_price": "875000",
        "bedrooms": "3",
        "bathrooms": "2.5",
        "interior_sqft": 2250,
        "lot_sqft": 1800,
        "year_built": 2016,
        "hoa_monthly": "310",
        "annual_taxes": "13800",
        "features": ["Roof deck", "Attached garage", "Fireplace", "Corner exposure"],
        "restrictions": [],
        "description": "A bright corner townhouse with three levels and skyline-facing roof deck.",
    },
    {
        "external_ref": "BOOP-BOS-009",
        "seller": 7,
        "property_type": "brownstone",
        "address_line1": "9 West Cedar Street",
        "city": "Boston",
        "region": "MA",
        "postal_code": "02108",
        "list_price": "2450000",
        "bedrooms": "3",
        "bathrooms": "2.5",
        "interior_sqft": 2380,
        "year_built": 1860,
        "annual_taxes": "21600",
        "features": ["Garden patio", "Original millwork", "Two fireplaces", "Study"],
        "restrictions": [{"type": "historic", "detail": "Beacon Hill architectural district"}],
        "description": "A composed Beacon Hill home with preserved detail and a private garden.",
    },
]


async def get_or_create_party(session: AsyncSession, name: str, email: str, cohort: str) -> Party:
    party = await session.scalar(select(Party).where(Party.email == email))
    if party is None:
        party = Party(name=name, kind="individual", email=email, metadata_={"seeded": True})
        session.add(party)
        await session.flush()
    else:
        party.name = name
        party.metadata_ = {**party.metadata_, "seeded": True, "cohort": cohort}
    return party


async def get_or_create_agent(
    session: AsyncSession,
    party: Party,
    name: str,
    role: AgentRole,
    patience: int,
    aggressiveness: int,
    price_limit: str,
    financing: str | None = None,
) -> AgentProfile:
    agent = await session.scalar(
        select(AgentProfile).where(
            AgentProfile.party_id == party.id,
            AgentProfile.role == role,
        )
    )
    strategy = {
        "seeded": True,
        "financing": financing or "seller",
        "closing_days": 21 + (patience % 4) * 7,
        "earnest_money_pct": 3 if aggressiveness > 60 else 2,
        "contingency_posture": "flexible" if aggressiveness > 70 else "balanced",
    }
    if agent is None:
        agent = AgentProfile(party_id=party.id, role=role)
        session.add(agent)
    agent.name = name
    agent.patience = patience
    agent.aggressiveness = aggressiveness
    agent.strategy = strategy
    agent.enabled = True
    agent.price_ceiling = Decimal(price_limit) if role == AgentRole.BUYER else None
    agent.price_floor = Decimal(price_limit) if role == AgentRole.SELLER else None
    await session.flush()
    return agent


async def seed() -> None:
    async with SessionLocal() as session:
        buyer_agents = []
        for name, email, agent_name, patience, aggression, ceiling, financing in BUYERS:
            party = await get_or_create_party(session, name, email, "buyer")
            buyer_agents.append(
                await get_or_create_agent(
                    session,
                    party,
                    agent_name,
                    AgentRole.BUYER,
                    patience,
                    aggression,
                    ceiling,
                    financing,
                )
            )

        seller_agents = []
        for name, email, agent_name, patience, aggression, floor in SELLERS:
            party = await get_or_create_party(session, name, email, "seller")
            seller_agents.append(
                await get_or_create_agent(
                    session,
                    party,
                    agent_name,
                    AgentRole.SELLER,
                    patience,
                    aggression,
                    floor,
                )
            )

        properties = []
        for spec in PROPERTIES:
            values = dict(spec)
            seller_index = values.pop("seller")
            external_ref = values["external_ref"]
            property_ = await session.scalar(
                select(Property).where(Property.external_ref == external_ref)
            )
            if property_ is None:
                property_ = Property(external_ref=external_ref)
                session.add(property_)
            for key, value in values.items():
                if key in {
                    "list_price",
                    "bedrooms",
                    "bathrooms",
                    "hoa_monthly",
                    "annual_taxes",
                }:
                    value = Decimal(value)
                setattr(property_, key, value)
            property_.status = PropertyStatus.ACTIVE
            property_.country = "US"
            property_.currency = "USD"
            property_.disclosures = property_.disclosures or []
            property_.valuation = {
                "automated_low": int(Decimal(values["list_price"]) * Decimal("0.94")),
                "automated_high": int(Decimal(values["list_price"]) * Decimal("1.04")),
                "confidence": 0.82,
                "source": "Boop demo AVM",
            }
            property_.geo = property_.geo or {}
            property_.custom_metadata = {
                **(property_.custom_metadata or {}),
                "seeded": True,
                "listing_agent_id": seller_agents[seller_index].id,
                "listing_agent_name": seller_agents[seller_index].name,
            }
            properties.append(property_)
        await session.commit()
        print(
            f"Seeded marketplace: {len(buyer_agents)} buyers, "
            f"{len(seller_agents)} sellers, {len(properties)} properties"
        )


if __name__ == "__main__":
    asyncio.run(seed())
